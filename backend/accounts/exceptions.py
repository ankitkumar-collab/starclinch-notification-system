from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class InvalidCredentials(APIException):
    status_code = 400
    default_detail = "Invalid username or password."
    default_code = "invalid_credentials"


def api_exception_handler(exc, context):
    """Return a stable error envelope without echoing credentials or input values."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(data, dict) and "detail" in data:
        detail = data["detail"]
        error = {
            "code": getattr(detail, "code", getattr(exc, "default_code", "error")),
            "message": str(detail),
        }
    else:
        error = {
            "code": "validation_error",
            "message": "The request could not be validated.",
            "details": data,
        }

    response.data = {"error": error}
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return response
