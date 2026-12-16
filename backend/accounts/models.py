from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Project user model; extend with account-specific fields as needed."""

