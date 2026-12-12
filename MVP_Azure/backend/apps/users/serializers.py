from rest_framework import serializers

from config.api import StrictSerializer, TextField, UUIDField


class StrictEmailField(serializers.EmailField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class LoginSerializer(StrictSerializer):
    email = StrictEmailField(max_length=254)
    password = TextField(max_length=4096, trim_whitespace=False, write_only=True)


class RegistrationSerializer(StrictSerializer):
    name = TextField(max_length=150)
    email = StrictEmailField(max_length=254)
    password = TextField(min_length=12, max_length=128, trim_whitespace=False, write_only=True)
    confirm_password = TextField(min_length=12, max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": [serializers.ErrorDetail("Las contraseñas no coinciden.", code="password_mismatch")]})
        from django.contrib.auth.password_validation import CommonPasswordValidator, NumericPasswordValidator, UserAttributeSimilarityValidator
        from django.core.exceptions import ValidationError
        from .models import User
        user = User(email=attrs["email"], name=attrs["name"])
        try:
            for validator in (CommonPasswordValidator(), NumericPasswordValidator(), UserAttributeSimilarityValidator(user_attributes=("email", "name"))):
                validator.validate(attrs["password"], user)
        except ValidationError as error:
            raise serializers.ValidationError({"password": [serializers.ErrorDetail(item.message, code=item.code or "invalid") for item in error.error_list]}) from None
        attrs.pop("confirm_password")
        return attrs


class UserSerializer(serializers.Serializer):
    id = UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    name = serializers.CharField(read_only=True)
