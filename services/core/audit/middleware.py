from django.conf import settings
from django.contrib.auth.views import redirect_to_login

# /api/v1/load checks its own secret token (see audit/load.py).
PUBLIC_PREFIXES = ("/login/", "/health/", "/metrics", "/static/", "/admin/", "/api/v1/load")


class LoginRequiredMiddleware:
    """Every page needs a login, except login, health, metrics and static files.

    The Django admin has its own login, so it is left to the admin site.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if not request.user.is_authenticated and not path.startswith(PUBLIC_PREFIXES):
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        return self.get_response(request)
