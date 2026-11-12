import logging

from .models import RegistroAuditoria

logger = logging.getLogger("auditoria")


def obtener_ip(request):
    """IP del cliente. Solo se confía en REMOTE_ADDR (X-Forwarded-For es falsificable
    salvo que lo fije un proxy propio)."""
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR")


def registrar(accion, request=None, usuario=None, objeto="", detalle=""):
    """Guarda el evento en la base de datos y en logs/auditoria.log."""
    if usuario is None and request is not None and getattr(request, "user", None):
        usuario = request.user if request.user.is_authenticated else None
    nombre = usuario.get_username() if usuario else ""
    registro = RegistroAuditoria.objects.create(
        usuario=usuario,
        nombre_usuario=nombre,
        accion=accion,
        objeto=str(objeto)[:200],
        detalle=detalle,
        ip=obtener_ip(request),
    )
    logger.info("%s usuario=%s ip=%s objeto=%s %s", accion, nombre or "sistema", registro.ip, objeto, detalle)
    return registro
