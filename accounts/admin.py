from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'is_2fa_configured', 'updated_at')
    list_filter = ('is_2fa_configured',)
    search_fields = ('user__username',)
    actions = ['reset_2fa']

    @admin.action(description='重設 2FA（下次登入需重新設定）')
    def reset_2fa(self, request, queryset):
        queryset.update(totp_secret='', is_2fa_configured=False)
