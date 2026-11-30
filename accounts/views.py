import base64
from io import BytesIO

import pyotp
import qrcode
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import UserProfile

TOTP_ISSUER = '銷售預測系統'
SESSION_PENDING_USER_KEY = '2fa_pending_user_id'
SESSION_VERIFIED_KEY = '2fa_verified'


def _get_or_create_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def _build_qrcode_data_uri(otp_uri: str) -> str:
    img = qrcode.make(otp_uri)
    buf = BytesIO()
    img.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f'data:image/png;base64,{b64}'


@require_http_methods(['GET', 'POST'])
def login_view(request):
    """帳號密碼登入。密碼正確後進入 2FA 流程。"""
    if request.user.is_authenticated and request.session.get(SESSION_VERIFIED_KEY):
        return redirect('/')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is None:
            messages.error(request, '帳號或密碼錯誤')
            return render(request, 'accounts/login.html', {'username': username})

        request.session.flush()
        request.session[SESSION_PENDING_USER_KEY] = user.pk

        profile = _get_or_create_profile(user)
        if not profile.is_2fa_configured:
            return redirect('accounts:setup_2fa')
        return redirect('accounts:verify_2fa')

    return render(request, 'accounts/login.html')


def _get_pending_user(request):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    pending_id = request.session.get(SESSION_PENDING_USER_KEY)
    if not pending_id:
        return None
    try:
        return User.objects.get(pk=pending_id)
    except User.DoesNotExist:
        return None


@require_http_methods(['GET', 'POST'])
def setup_2fa_view(request):
    """首次設定：產生密鑰、顯示 QR Code，驗證後啟用 2FA。"""
    user = _get_pending_user(request)
    if user is None:
        messages.error(request, '請先登入')
        return redirect('accounts:login')

    profile = _get_or_create_profile(user)
    if profile.is_2fa_configured:
        return redirect('accounts:verify_2fa')

    if not profile.totp_secret:
        profile.totp_secret = pyotp.random_base32()
        profile.save(update_fields=['totp_secret', 'updated_at'])

    totp = pyotp.TOTP(profile.totp_secret)
    otp_uri = totp.provisioning_uri(name=user.username, issuer_name=TOTP_ISSUER)
    qr_data_uri = _build_qrcode_data_uri(otp_uri)

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        if totp.verify(code, valid_window=1):
            profile.is_2fa_configured = True
            profile.save(update_fields=['is_2fa_configured', 'updated_at'])
            login(request, user)
            request.session[SESSION_VERIFIED_KEY] = True
            request.session.pop(SESSION_PENDING_USER_KEY, None)
            messages.success(request, '雙因子驗證設定完成，登入成功')
            return redirect('/')
        messages.error(request, '驗證碼錯誤，請再試一次')

    return render(request, 'accounts/setup_2fa.html', {
        'username': user.username,
        'secret': profile.totp_secret,
        'qr_data_uri': qr_data_uri,
    })


@require_http_methods(['GET', 'POST'])
def verify_2fa_view(request):
    """一般登入時的 TOTP 驗證步驟。"""
    user = _get_pending_user(request)
    if user is None:
        messages.error(request, '請先登入')
        return redirect('accounts:login')

    profile = _get_or_create_profile(user)
    if not profile.is_2fa_configured:
        return redirect('accounts:setup_2fa')

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        totp = pyotp.TOTP(profile.totp_secret)
        if totp.verify(code, valid_window=1):
            login(request, user)
            request.session[SESSION_VERIFIED_KEY] = True
            request.session.pop(SESSION_PENDING_USER_KEY, None)
            return redirect('/')
        messages.error(request, '驗證碼錯誤')

    return render(request, 'accounts/verify_2fa.html', {'username': user.username})


@login_required
def logout_view(request):
    logout(request)
    return redirect('accounts:login')
