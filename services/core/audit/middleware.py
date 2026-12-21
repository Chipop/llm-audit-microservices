from django.conf import settings
from django.contrib.auth.views import redirect_to_login

PUBLIC_PREFIXES = ("/login/", "/health/", "/metrics", "/static/", "/admin/", "/loadtest/")


class LoginRequiredMiddleware:
    """Every page needs a login, except login, health, metrics, load-test and static files.

    /loadtest/ answers 404 unless LOADTEST_ENDPOINT is on (dev only).

    The Django admin has its own login, so it is left to the admin site.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if not request.user.is_authenticated and not path.startswith(PUBLIC_PREFIXES):
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        return self.get_response(request)
