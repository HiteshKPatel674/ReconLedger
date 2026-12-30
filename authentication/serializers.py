from django.db import transaction
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'phone_number', 'is_active', 'is_staff', 'date_joined', 'created_at', 'updated_at')
        read_only_fields = ('id', 'is_active', 'is_staff', 'date_joined', 'created_at', 'updated_at')

from customers.models import Merchant

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ('email', 'password', 'password_confirm', 'first_name', 'last_name', 'phone_number')

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({"password": "Password fields didn't match."})
        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')
        with transaction.atomic():
            user = User.objects.create_user(
                email=validated_data['email'],
                password=validated_data['password'],
                first_name=validated_data.get('first_name', ''),
                last_name=validated_data.get('last_name', ''),
                phone_number=validated_data.get('phone_number', '')
            )
            business_name = f"{user.first_name} {user.last_name}".strip() or user.email.split('@')[0]
            Merchant.objects.get_or_create(
                owner=user,
                defaults={
                    'business_name': business_name or 'My Business',
                    'email': user.email,
                    'phone_number': user.phone_number or ''
                }
            )
        return user
