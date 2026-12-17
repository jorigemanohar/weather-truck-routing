from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class UpstreamServiceError(Exception):
    """Raised when an external service (ORS, Open-Meteo) fails or is misconfigured."""

    def __init__(self, message, service="upstream", status_code=None):
        super().__init__(message)
        self.service = service
        self.status_code = status_code


def api_exception_handler(exc, context):
    if isinstance(exc, UpstreamServiceError):
        return Response({"detail": str(exc), "service": exc.service}, status=502)
    return drf_exception_handler(exc, context)
