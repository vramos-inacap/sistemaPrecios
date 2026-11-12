"""Control de acceso basado en roles (RBAC) definido por el Líder de TI en la Etapa 1.

La matriz es explícita y está en un solo lugar: es fácil de revisar y de probar
(OWASP A01 - Broken Access Control: "denegar por defecto").
"""
ADMINISTRADOR = "Administrador"
ANALISTA = "Analista"
LECTOR = "Lector"
ROLES = [ADMINISTRADOR, ANALISTA, LECTOR]

# acción -> roles que la pueden realizar
PERMISOS = {
    "ver_dashboard": {ADMINISTRADOR, ANALISTA, LECTOR},
    "exportar_reportes": {ADMINISTRADOR, ANALISTA, LECTOR},
    "gestionar_productos": {ADMINISTRADOR, ANALISTA},
    "ejecutar_extraccion": {ADMINISTRADOR, ANALISTA},
    "gestionar_competidores": {ADMINISTRADOR},
    "configurar_sistema": {ADMINISTRADOR},
    "ver_auditoria": {ADMINISTRADOR},
}


def rol_de(usuario):
    """Devuelve el rol del usuario o None. Un superusuario se trata como Administrador."""
    if not usuario or not usuario.is_authenticated or not usuario.is_active:
        return None
    if usuario.is_superuser:
        return ADMINISTRADOR
    nombres = set(usuario.groups.values_list("name", flat=True))
    for rol in ROLES:  # orden de mayor a menor privilegio
        if rol in nombres:
            return rol
    return None


def puede(usuario, accion):
    if accion not in PERMISOS:
        # Una acción no registrada se deniega siempre.
        return False
    return rol_de(usuario) in PERMISOS[accion]
