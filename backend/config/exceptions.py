from __future__ import annotations

from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    message = response.data.get("detail") if isinstance(response.data, dict) and "detail" in response.data else "Request failed"
    response.data = {
        "error": {
            "status_code": response.status_code,
            "message": str(message),
            "details": response.data,
        }
    }
    return response
