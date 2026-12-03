from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Agent, Profile

DEFAULT_PHOTO = Agent._meta.get_field("photo").default


class ProfileSerializer(serializers.ModelSerializer):
    """Aadhaar and PAN are never sent to the browser."""
    class Meta:
        model = Profile
        fields = ["phone_number", "date_of_birth", "gender", "address", "city", "state", "pincode", "is_kyc_verified"]
        read_only_fields = ["is_kyc_verified"]

    def validate_phone_number(self, value):
        digits = "".join(c for c in value or "" if c.isdigit())[-10:]
        if len(digits) != 10:
            raise serializers.ValidationError("Enter a 10-digit mobile number.")
        return digits

    def validate_pincode(self, value):
        if value and not (value.isascii() and value.isdigit() and len(value) == 6):
            raise serializers.ValidationError("A pincode has 6 digits.")
        return value


class UserSerializer(serializers.ModelSerializer):
    profile = ProfileSerializer(read_only=True)
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "name", "first_name", "last_name", "email", "is_staff", "profile"]

    def get_name(self, user) -> str:
        return user.first_name or user.username


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    class Meta:
        model = User
        fields = ["username", "email", "first_name", "last_name", "password"]
        extra_kwargs = {"email": {"required": True, "allow_blank": False}}

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, data):
        draft = User(**{k: v for k, v in data.items() if k != "password"})
        try:
            validate_password(data["password"], draft)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})
        return data

    def create(self, data):
        return User.objects.create_user(**data)


class AgentSerializer(serializers.ModelSerializer):
    photo = serializers.SerializerMethodField()

    class Meta:
        model = Agent
        fields = ["id", "name", "photo", "location", "state", "specialization", "languages",
                  "phone_number", "experience_years", "rating", "is_verified"]

    def get_photo(self, agent) -> str:
        return agent.photo.url if agent.photo and agent.photo.name != DEFAULT_PHOTO else ""
