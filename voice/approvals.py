"""Short-lived, single-use approvals for client-confirmed voice actions."""

import hashlib
import hmac
import json
import uuid
from decimal import Decimal
from uuid import UUID

from django.core import signing


APPROVAL_SALT = "paytmreconcile.voice-action-approval.v1"
APPROVAL_MAX_AGE_SECONDS = 300


class VoiceApprovalError(Exception):
    """A voice action approval is missing, invalid, expired, or mismatched."""


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items() if key != "approval_token"}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def voice_actions_digest(actions):
    canonical = _json_value(actions)
    encoded = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def issue_voice_action_approval(*, user, merchant, actions):
    """Sign a normalized action batch; only financial actions carry the token."""
    payload = {
        "user_id": str(user.pk),
        "merchant_id": str(merchant.pk),
        "nonce": uuid.uuid4().hex,
        "actions_digest": voice_actions_digest(actions),
    }
    return signing.dumps(payload, salt=APPROVAL_SALT, compress=True)


def verify_voice_action_approval(*, token, user, merchant, actions):
    try:
        payload = signing.loads(
            token,
            salt=APPROVAL_SALT,
            max_age=APPROVAL_MAX_AGE_SECONDS,
        )
    except signing.BadSignature as exc:
        raise VoiceApprovalError(
            "Voice approval is invalid or expired. Please interpret and confirm the request again."
        ) from exc

    if not isinstance(payload, dict) or not payload.get("nonce"):
        raise VoiceApprovalError("Voice approval is invalid. Please interpret the request again.")
    if payload.get("user_id") != str(user.pk) or payload.get("merchant_id") != str(merchant.pk):
        raise VoiceApprovalError("Voice approval belongs to a different user or merchant.")

    expected_digest = voice_actions_digest(actions)
    actual_digest = payload.get("actions_digest", "")
    if not isinstance(actual_digest, str) or not hmac.compare_digest(actual_digest, expected_digest):
        raise VoiceApprovalError("Voice actions changed after approval. Please interpret them again.")

    return payload["nonce"], expected_digest
