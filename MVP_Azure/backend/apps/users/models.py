from uuid import uuid4

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower

from .managers import UserManager


class User(AbstractUser):
    username = None
    first_name = None
    last_name = None

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    # Django's default authentication backend requires a unique USERNAME_FIELD.
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=150)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="users_user_email_lower_unique"),
        ]

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name


class LoginAttempt(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    failures = models.JSONField(default=list)
    expires_at = models.DateTimeField(db_index=True)
