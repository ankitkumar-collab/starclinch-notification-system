import re

from django.core.exceptions import ValidationError


VARIABLE_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
SOURCE_PATH_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}(\.[A-Za-z][A-Za-z0-9_]{0,63})*$")
SENSITIVE_SOURCE_PARTS = ("password", "secret", "token", "apikey", "privatekey", "p256dh", "authkey")


def validate_variable_mappings(value):
    """Allow only simple placeholder-to-context-path mappings; never expressions."""
    if not isinstance(value, dict):
        raise ValidationError("Variable mappings must be a JSON object.")
    if len(value) > 50:
        raise ValidationError("A template can define at most 50 variable mappings.")

    for placeholder, source_path in value.items():
        if not isinstance(placeholder, str) or not VARIABLE_NAME_PATTERN.fullmatch(placeholder):
            raise ValidationError("Variable names must be simple identifiers of up to 64 characters.")
        if not isinstance(source_path, str) or not SOURCE_PATH_PATTERN.fullmatch(source_path):
            raise ValidationError(
                "Variable sources must be dotted field paths such as 'user.first_name'; expressions are not allowed."
            )
        normalized_segments = ["".join(character for character in part.lower() if character.isalnum()) for part in source_path.split(".")]
        if any(part in segment for segment in normalized_segments for part in SENSITIVE_SOURCE_PARTS):
            raise ValidationError("Variable sources cannot reference passwords, credentials, or private push keys.")
