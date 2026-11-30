from django.conf import settings
from django.shortcuts import redirect

from .views import SESSION_VERIFIED_KEY

EXEMPT_PREFIXES = (
    '/accounts/',
    '/static/',
    '/media/',
)


class Require2FAMiddleware:
    """所有頁面都必須登入 + 完成 2FA 驗證；未通過則導向 /accounts/login/"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if any(path.startswith(p) for p in EXEMPT_PREFIXES):
            return self.get_response(request)

        if not request.user.is_authenticated:
            return redirect(f'{settings.LOGIN_URL}?next={path}')

        if not request.session.get(SESSION_VERIFIED_KEY):
            return redirect(settings.LOGIN_URL)

        return self.get_response(request)
