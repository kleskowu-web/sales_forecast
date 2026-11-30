from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """儲存使用者的 TOTP 密鑰與 2FA 設定狀態"""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    totp_secret = models.CharField('TOTP 密鑰', max_length=64, blank=True, default='')
    is_2fa_configured = models.BooleanField('已完成 2FA 設定', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '使用者 2FA 設定'
        verbose_name_plural = '使用者 2FA 設定'

    def __str__(self):
        return f'{self.user.username} 的 2FA 設定'
