from decimal import Decimal
import math

from rest_framework import serializers


class VoiceActionSerializer(serializers.Serializer):
    """Validate the client-confirmed action payload at the API boundary."""

    intent = serializers.ChoiceField(choices=(
        "CREATE_INVOICE",
        "RECORD_PAYMENT",
        "SHOW_CUSTOMER",
        "SHOW_PENDING_PAYMENTS",
        "SHOW_INVOICE",
        "SHOW_REVIEW_QUEUE",
        "DASHBOARD_SUMMARY",
        "REPORT_SUMMARY",
        "UNSUPPORTED_INTENT",
    ))
    customer_id = serializers.UUIDField(required=False)
    invoice_id = serializers.UUIDField(required=False)
    customer_name = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=255
    )
    invoice_number = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=100
    )
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
    )
    confidence = serializers.FloatField(required=False, min_value=0, max_value=1)
    payment_status = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    approval_token = serializers.CharField(required=False, write_only=True, max_length=2048)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            unknown_fields = set(data) - set(self.fields)
            if unknown_fields:
                raise serializers.ValidationError({
                    "non_field_errors": [
                        "Unexpected action fields: " + ", ".join(sorted(unknown_fields))
                    ]
                })
        return super().to_internal_value(data)

    def validate(self, attrs):
        intent = attrs["intent"]
        confidence = attrs.get("confidence")
        if confidence is not None and not math.isfinite(confidence):
            raise serializers.ValidationError({"confidence": "Must be a finite number."})
        if intent == "CREATE_INVOICE":
            if "customer_id" not in attrs:
                raise serializers.ValidationError({"customer_id": "This field is required."})
            if attrs.get("amount") is None:
                raise serializers.ValidationError({"amount": "A positive amount is required."})
        elif intent == "RECORD_PAYMENT":
            if attrs.get("amount") is None:
                raise serializers.ValidationError({"amount": "A positive amount is required."})
            if "invoice_id" not in attrs and "customer_id" not in attrs:
                raise serializers.ValidationError(
                    "A customer or invoice is required to record a payment."
                )
        return attrs


class VoiceExecutionSerializer(serializers.Serializer):
    actions = VoiceActionSerializer(many=True, allow_empty=False, max_length=20)
