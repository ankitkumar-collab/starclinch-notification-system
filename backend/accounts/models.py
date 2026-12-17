from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class User(AbstractUser):
    """Project user model; extend with account-specific fields as needed."""

    phone_number = models.CharField(
        max_length=16,
        blank=True,
        validators=[RegexValidator(r"^\+?[1-9][0-9]{7,14}$", "Enter an international phone number in E.164 format.")],
    )

