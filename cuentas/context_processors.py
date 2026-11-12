from .roles import PERMISOS, puede, rol_de


def rol_usuario(request):
    """Expone el rol y los permisos a las plantillas para mostrar u ocultar botones.
    (Ocultar es solo usabilidad: la seguridad real está en el decorador de cada vista.)"""
    usuario = getattr(request, "user", None)
    return {
        "rol_actual": rol_de(usuario),
        "permisos": {accion: puede(usuario, accion) for accion in PERMISOS},
    }
