import os

from django.http import JsonResponse
from django.views.decorators.http import require_GET


def _service_name():
    return os.environ.get("SERVICE_NAME", "llm-audit-service")


@require_GET
def liveness(request):
    return JsonResponse({"status": "ok"})


@require_GET
def readiness(request):
    return JsonResponse({"status": "ready", "service": _service_name()})


@require_GET
def metadata(request):
    return JsonResponse({"service": _service_name(), "version": "0.1.0"})
