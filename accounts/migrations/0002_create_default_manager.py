from django.db import migrations


DEFAULT_USERNAME = 'manage@sys'
DEFAULT_PASSWORD = 'manage@sys'


def create_default_manager(apps, schema_editor):
    """建立預設 manager 帳號 (若尚未存在)。密碼與帳號皆為 manage@sys。"""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user, created = User.objects.get_or_create(
        username=DEFAULT_USERNAME,
        defaults={
            'is_staff': True,
            'is_superuser': True,
            'email': '',
        },
    )
    if created:
        user.set_password(DEFAULT_PASSWORD)
        user.save()


def remove_default_manager(apps, schema_editor):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    User.objects.filter(username=DEFAULT_USERNAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(create_default_manager, remove_default_manager),
    ]
