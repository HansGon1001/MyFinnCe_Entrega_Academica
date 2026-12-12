from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.db.models.functions import Lower


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return (email or "").strip().lower()

    def get_by_natural_key(self, username):
        return self.alias(email_lower=Lower("email")).get(
            email_lower=self.normalize_email(username),
        )

    async def aget_by_natural_key(self, username):
        return await self.alias(email_lower=Lower("email")).aget(
            email_lower=self.normalize_email(username),
        )

    def _create_user(self, email, name, password, **extra_fields):
        user = self.model(
            email=self.normalize_email(email),
            name=(name or "").strip(),
            **extra_fields,
        )
        user.clean_fields(exclude={"password"})
        if password == "":
            raise ValidationError({"password": "La contraseña no puede estar vacía."})
        user.password = make_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, name, password, **extra_fields)

    create_user.alters_data = True

    def create_superuser(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True or extra_fields["is_superuser"] is not True:
            raise ValueError("El superusuario requiere is_staff=True e is_superuser=True.")
        if not password:
            raise ValidationError({"password": "El superusuario requiere una contraseña."})
        return self._create_user(email, name, password, **extra_fields)

    create_superuser.alters_data = True
