from django.conf import settings
from django.db import models


class RegistroAuditoria(models.Model):
    """Bitácora inalterable de acciones relevantes (Ley 21.459 de Delitos Informáticos).

    Permite reconstruir quién hizo qué, cuándo y desde dónde ante un incidente
    (acceso indebido, alteración de datos) y aportar evidencia a una denuncia.
    """

    class Accion(models.TextChoices):
        LOGIN_OK = "LOGIN_OK", "Inicio de sesión"
        LOGIN_FALLIDO = "LOGIN_FALLIDO", "Inicio de sesión fallido"
        LOGIN_BLOQUEADO = "LOGIN_BLOQUEADO", "Cuenta bloqueada temporalmente"
        LOGOUT = "LOGOUT", "Cierre de sesión"
        ACCESO_DENEGADO = "ACCESO_DENEGADO", "Acceso denegado (403)"
        CREAR = "CREAR", "Creación"
        MODIFICAR = "MODIFICAR", "Modificación"
        ELIMINAR = "ELIMINAR", "Eliminación"
        EXTRACCION = "EXTRACCION", "Ejecución de extracción"
        ERROR_CAPTURA = "ERROR_CAPTURA", "Error de captura"
        ALERTA = "ALERTA", "Alerta enviada"
        EXPORTAR = "EXPORTAR", "Exportación de reporte"
        CONFIGURACION = "CONFIGURACION", "Cambio de configuración"

    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    nombre_usuario = models.CharField(max_length=150, blank=True)
    accion = models.CharField(max_length=20, choices=Accion.choices, db_index=True)
    objeto = models.CharField(max_length=200, blank=True)
    detalle = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.nombre_usuario or 'sistema'} {self.accion}"

    def save(self, *args, **kwargs):
        # Solo se permite insertar: un registro de auditoría no se edita.
        if self.pk:
            raise PermissionError("Los registros de auditoría son de solo inserción.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Los registros de auditoría no se pueden eliminar.")
