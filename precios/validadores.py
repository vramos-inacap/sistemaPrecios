"""Validación de entradas (OWASP A03 - Injection, y SSRF).

Enfoque de lista blanca: se define lo que SÍ se acepta y todo lo demás se rechaza.
"""
import ipaddress
import re
import socket
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError

ESQUEMAS_PERMITIDOS = {"http", "https"}
# Selectores CSS simples: letras, números, ., #, -, _, espacios, >, [, ], =, ", :
PATRON_SELECTOR = re.compile(r'^[A-Za-z0-9\s\.\#\-\_\>\[\]\=\"\'\:\(\),\*]{1,200}$')


def validar_selector_css(valor):
    if valor and not PATRON_SELECTOR.match(valor):
        raise ValidationError("El selector CSS contiene caracteres no permitidos.")


def _pertenece_al_dominio(host, dominio):
    host, dominio = host.lower().rstrip("."), dominio.lower().rstrip(".")
    return host == dominio or host.endswith("." + dominio)


def validar_url_competidor(url, dominio):
    """La URL debe ser http(s) y pertenecer al dominio autorizado del competidor."""
    partes = urlsplit(url)
    if partes.scheme not in ESQUEMAS_PERMITIDOS:
        raise ValidationError({"url": "Solo se permiten URLs http o https."})
    if partes.username or partes.password:
        raise ValidationError({"url": "La URL no puede contener credenciales."})
    if not partes.hostname or not _pertenece_al_dominio(partes.hostname, dominio):
        raise ValidationError({"url": f"La URL debe pertenecer al dominio del competidor ({dominio})."})


def es_destino_permitido(url):
    """Protección SSRF: impide que el scraper consulte la red interna (localhost,
    10.x, 192.168.x, metadatos del proveedor cloud 169.254.169.254, etc.)."""
    if getattr(settings, "SCRAPER_PERMITIR_RED_LOCAL", False):
        return True
    host = urlsplit(url).hostname
    if not host:
        return False
    try:
        direcciones = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror:
        return False
    for direccion in direcciones:
        ip = ipaddress.ip_address(direccion)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True
