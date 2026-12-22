"""Load-test endpoint: a fixed, small amount of CPU work per request.

Each request burns `ms` milliseconds of CPU (10 by default). core-web is
limited to 0.5 CPU per pod, so one pod saturates at about 0.5 s / 10 ms =
50 requests per second. The HorizontalPodAutoscaler adds pods before that point,
and when new pods no longer fit on the nodes, the AKS cluster autoscaler adds nodes.

The endpoint answers only with the X-Load-Token header equal to LOAD_TEST_TOKEN
(a secret). Without a configured token it does not exist (404), so nobody can
use it to load the server.
"""

import hashlib
import hmac
import os
import socket
import time

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET

DEFAULT_MS = 10
MAX_MS = 100


def burn_cpu(ms: int) -> int:
    """Hash until `ms` milliseconds of this thread's CPU time are used; returns the rounds."""
    deadline = time.thread_time() + ms / 1000
    digest = b"llm-audit"
    rounds = 0
    while time.thread_time() < deadline:
        digest = hashlib.sha256(digest).digest()
        rounds += 1
    return rounds


@require_GET
def load(request):
    token = settings.LOAD_TEST_TOKEN
    given = request.headers.get("X-Load-Token", "")
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404
    try:
        ms = int(request.GET.get("ms", DEFAULT_MS))
    except ValueError:
        ms = DEFAULT_MS
    ms = max(1, min(ms, MAX_MS))
    rounds = burn_cpu(ms)
    return JsonResponse({"cpu_ms": ms, "rounds": rounds, "pod": os.environ.get("HOSTNAME") or socket.gethostname()})
