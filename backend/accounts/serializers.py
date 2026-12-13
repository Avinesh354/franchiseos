from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from operations.models import Branch

from .models import Organization, User


def revoke_sessions(user):
    """Blacklist every refresh token the user holds."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class MeSerializer(serializers.ModelSerializer):
    organization = serializers.CharField(source="organization.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)

    class Meta:
        model = User
        fields = ["id", "username", "role", "organization", "branch", "branch_name"]


class RegisterSerializer(serializers.Serializer):
    business_name = serializers.CharField(max_length=120)
    username = serializers.CharField(max_length=150, validators=User._meta.get_field("username").validators)
    password = serializers.CharField(write_only=True)

    def validate_username(self, value):
        if value.lower().startswith("demo_"):
            raise serializers.ValidationError("Names starting with demo_ are reserved.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate(self, attrs):
        validate_password(attrs["password"], User(username=attrs["username"]))
        return attrs

    @transaction.atomic
    def create(self, data):
        organization = Organization.objects.create(name=data["business_name"])
        return User.objects.create_user(
            username=data["username"],
            password=data["password"],
            organization=organization,
            role=User.Role.OWNER,
        )


class TeamSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    role = serializers.ChoiceField(choices=["manager", "staff"])
    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.none(), allow_null=True, required=False
    )
    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)

    class Meta:
        model = User
        fields = ["id", "username", "password", "role", "branch", "branch_name", "is_active"]

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context["request"].user.organization
        fields["branch"].queryset = Branch.objects.filter(organization=organization)
        return fields

    def validate_username(self, value):
        if value.lower().startswith("demo_"):
            if not self.instance or value != self.instance.username:
                raise serializers.ValidationError("Names starting with demo_ are reserved.")
        return value

    def validate(self, attrs):
        if settings.DEMO_MODE and self.instance and self.instance.username.startswith("demo_"):
            raise serializers.ValidationError({"detail": "The demo accounts are read-only."})
        role = attrs.get("role", getattr(self.instance, "role", None))
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        if role == "staff" and not branch:
            raise serializers.ValidationError({"branch": "Staff must be assigned to a branch."})
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "This field is required."})
        if attrs.get("password"):
            candidate = self.instance or User(username=attrs.get("username", ""))
            validate_password(attrs["password"], candidate)
        return attrs

    def create(self, data):
        return User.objects.create_user(**data)

    def update(self, instance, data):
        password = data.pop("password", None)
        if password:
            instance.set_password(password)
        instance = super().update(instance, data)
        if password or not instance.is_active:
            revoke_sessions(instance)
        return instance
