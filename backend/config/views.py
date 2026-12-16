"""Project-level endpoints that do not expose configuration or secrets."""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Return basic process health without querying or disclosing infrastructure."""
    return Response({"status": "ok"})
