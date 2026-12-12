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


class UserSerializer(serializers.Serializer):
    id = UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    name = serializers.CharField(read_only=True)
