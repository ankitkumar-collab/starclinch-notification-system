import re

from django.core.exceptions import ValidationError


VARIABLE_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
WHATSAPP_POSITION_PATTERN = re.compile(r"^[1-9][0-9]{0,2}$")
SOURCE_PATH_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}(\.[A-Za-z][A-Za-z0-9_]{0,63})*$")
SENSITIVE_SOURCE_PARTS = ("password", "secret", "token", "apikey", "privatekey", "p256dh", "authkey")
WHATSAPP_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,511}$")
WHATSAPP_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:_[A-Z]{2,4})?$")
WHATSAPP_CATEGORIES = {"AUTHENTICATION", "MARKETING", "UTILITY"}
WHATSAPP_COMPONENT_TYPE_PATTERN = re.compile(r"^[A-Z][A-Z_]{0,63}$")


def validate_variable_mappings(value):
    """Allow only simple placeholder-to-context-path mappings; never expressions."""
    if not isinstance(value, dict):
        raise ValidationError("Variable mappings must be a JSON object.")
    if len(value) > 50:
        raise ValidationError("A template can define at most 50 variable mappings.")

    for placeholder, source_path in value.items():
        if not isinstance(placeholder, str) or not (
            VARIABLE_NAME_PATTERN.fullmatch(placeholder) or WHATSAPP_POSITION_PATTERN.fullmatch(placeholder)
        ):
            raise ValidationError("Variable names must be simple identifiers or positive WhatsApp positions.")
        if not isinstance(source_path, str) or not SOURCE_PATH_PATTERN.fullmatch(source_path):
            raise ValidationError(
                "Variable sources must be dotted field paths such as 'user.first_name'; expressions are not allowed."
            )
        normalized_segments = ["".join(character for character in part.lower() if character.isalnum()) for part in source_path.split(".")]
        if any(part in segment for segment in normalized_segments for part in SENSITIVE_SOURCE_PARTS):
            raise ValidationError("Variable sources cannot reference passwords, credentials, or private push keys.")


def validate_whatsapp_template(value):
    """Validate the approved WhatsApp template record used by Cloud API."""
    if value == {}:
        return
    if not isinstance(value, dict):
        raise ValidationError("WhatsApp template data must be a JSON object.")

    name = value.get("name")
    if not isinstance(name, str) or not WHATSAPP_NAME_PATTERN.fullmatch(name):
        raise ValidationError("Use a lowercase WhatsApp template name with letters, digits, or underscores.")

    language = value.get("language")
    if not isinstance(language, str) or not WHATSAPP_LANGUAGE_PATTERN.fullmatch(language):
        raise ValidationError("Provide a WhatsApp language code such as en_US.")

    category = value.get("category")
    if not isinstance(category, str) or category not in WHATSAPP_CATEGORIES:
        raise ValidationError("Category must be AUTHENTICATION, MARKETING, or UTILITY.")
    if value.get("status") != "APPROVED":
        raise ValidationError("Only templates marked APPROVED can be configured.")

    components = value.get("components")
    if not isinstance(components, list) or not components or len(components) > 10:
        raise ValidationError("Provide between one and ten WhatsApp template components.")

    body_components = []
    for component in components:
        if not isinstance(component, dict):
            raise ValidationError("Each WhatsApp component must be a JSON object.")
        component_type = component.get("type")
        if not isinstance(component_type, str) or not WHATSAPP_COMPONENT_TYPE_PATTERN.fullmatch(component_type):
            raise ValidationError("Each WhatsApp component needs a valid uppercase type.")
        if "text" in component and not isinstance(component["text"], str):
            raise ValidationError("Component text must be a string.")
        if component_type == "BODY":
            body_components.append(component)
        if component_type == "BUTTONS" and not isinstance(component.get("buttons"), list):
            raise ValidationError("BUTTONS components must include a buttons array.")

    if len(body_components) != 1 or not body_components[0].get("text", "").strip():
        raise ValidationError("Provide exactly one BODY component with non-empty text.")

    provider_id = value.get("id")
    if provider_id is not None and (not isinstance(provider_id, str) or len(provider_id) > 128):
        raise ValidationError("WhatsApp template ID must be a string of at most 128 characters.")
