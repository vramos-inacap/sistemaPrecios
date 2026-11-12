from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import RegistroAuditoria
from .servicio import registrar


@receiver(user_logged_in)
def al_iniciar_sesion(sender, request, user, **kwargs):
    registrar(RegistroAuditoria.Accion.LOGIN_OK, request=request, usuario=user)


@receiver(user_logged_out)
def al_cerrar_sesion(sender, request, user, **kwargs):
    if user:
        registrar(RegistroAuditoria.Accion.LOGOUT, request=request, usuario=user)


@receiver(user_login_failed)
def al_fallar_login(sender, credentials, request=None, **kwargs):
    # Nunca se registra la contraseña, solo el nombre de usuario intentado.
    registrar(
        RegistroAuditoria.Accion.LOGIN_FALLIDO,
        request=request,
        objeto=credentials.get("username", "")[:150],
    )
