"""Etiquetas de presentación del panel privado.

Solo leen datos para mostrarlos en el menú lateral; no modifican nada.
"""
from datetime import timedelta

from django import template
from django.utils import timezone

from precios.models import Alerta

register = template.Library()


@register.simple_tag
def alertas_nuevas(horas=24):
    """Cantidad de alertas generadas en las últimas `horas` (contador del menú)."""
    desde = timezone.now() - timedelta(hours=horas)
    return Alerta.objects.filter(fecha__gte=desde).count()


@register.filter
def iniciales(texto):
    """'analista' -> 'A' (avatar de la barra superior)."""
    return (str(texto or "?").strip()[:1] or "?").upper()
