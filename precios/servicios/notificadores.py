"""Patrón Observer: los notificadores se suscriben a ServicioComparacionPrecios.

Agregar un canal nuevo (Slack, SMS, Teams) = crear otro observador, sin tocar
la lógica de comparación.
"""
import logging
from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import send_mail

from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar

logger = logging.getLogger("precios")


class IObservadorPrecios(ABC):
    @abstractmethod
    def actualizar(self, alerta):
        """Recibe la alerta generada por el sujeto observado."""


class NotificadorEmail(IObservadorPrecios):
    def __init__(self, destinatarios):
        self.destinatarios = list(destinatarios)

    def actualizar(self, alerta):
        if not self.destinatarios:
            logger.warning("Alerta sin destinatarios configurados: %s", alerta.mensaje)
            return
        mapeo = alerta.mapeo
        captura = alerta.captura
        cuerpo = [
            alerta.mensaje,
            "",
            f"Producto: {mapeo.producto.nombre} (SKU {mapeo.producto.sku})",
            f"Competidor: {mapeo.competidor.nombre}",
            f"URL: {mapeo.url}",
        ]
        if captura and captura.estado == captura.Estado.EXITOSA:
            cuerpo += [
                f"Precio propio: ${captura.precio_propio_referencia:,}".replace(",", "."),
                f"Precio competidor: ${captura.precio_producto:,} + envío ${captura.costo_envio:,} "
                f"= ${captura.precio_total:,}".replace(",", "."),
                f"Brecha: {alerta.brecha_pct:.2f} % (umbral {alerta.umbral_pct:.2f} %)".replace(".", ","),
            ]
        try:
            send_mail(
                subject=f"[Sistema de Precios] {alerta.get_tipo_display()}: {mapeo.producto.nombre}",
                message="\n".join(cuerpo),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=self.destinatarios,
            )
        except Exception as exc:  # un fallo de SMTP no debe detener la extracción
            logger.error("No se pudo enviar el correo de alerta: %s", exc)
            return
        alerta.enviada = True
        alerta.destinatarios = ", ".join(self.destinatarios)
        alerta.save(update_fields=["enviada", "destinatarios"])


class NotificadorRegistro(IObservadorPrecios):
    """Deja cada alerta en el log de auditoría del sistema."""

    def actualizar(self, alerta):
        registrar(RegistroAuditoria.Accion.ALERTA, objeto=str(alerta.mapeo), detalle=alerta.mensaje)
