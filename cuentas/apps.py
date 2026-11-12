from django.apps import AppConfig
from django.db.models.signals import post_migrate


def crear_roles(sender, **kwargs):
    from django.contrib.auth.models import Group

    from .roles import ROLES

    for rol in ROLES:
        Group.objects.get_or_create(name=rol)


class CuentasConfig(AppConfig):
    name = "cuentas"
    verbose_name = "Cuentas y roles"

    def ready(self):
        # Los tres roles existen siempre después de `migrate`.
        post_migrate.connect(crear_roles, sender=self)
