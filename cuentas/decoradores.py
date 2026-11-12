from functools import wraps

from django.core.exceptions import PermissionDenied

from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar

from .roles import puede


def requiere_permiso(accion):
    """Decorador de vista: responde 403 y deja registro si el rol no tiene la acción."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not puede(request.user, accion):
                registrar(
                    RegistroAuditoria.Accion.ACCESO_DENEGADO,
                    request=request,
                    objeto=request.path,
                    detalle=f"acción requerida: {accion}",
                )
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador
