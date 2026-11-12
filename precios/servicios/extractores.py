"""Patrón Adapter: cada sitio competidor se adapta a una interfaz común.

`IExtractorPrecios` es la interfaz del diagrama de clases. El resto del sistema
solo conoce esa interfaz, por lo que si un competidor cambia su HTML se
modifica únicamente su adaptador (RNF-01 bajo acoplamiento).
"""
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from precios.validadores import es_destino_permitido

TAMANO_MAXIMO_RESPUESTA = 2 * 1024 * 1024  # 2 MB: evita agotar memoria con respuestas gigantes


class ErrorExtraccion(Exception):
    """Cualquier falla al obtener o interpretar la página de un competidor."""


@dataclass(frozen=True)
class ResultadoExtraccion:
    precio_producto: int
    costo_envio: int

    @property
    def precio_total(self):
        return self.precio_producto + self.costo_envio


def convertir_monto(texto):
    """'$1.299.990' -> 1299990 ; 'Envío gratis' -> 0 ; '$ 5.990,00' -> 5990."""
    if texto is None:
        raise ErrorExtraccion("No se encontró el monto en la página")
    texto = str(texto).strip().lower()
    if "gratis" in texto or "free" in texto:
        return 0
    texto = re.sub(r",\d{1,2}\s*$", "", texto)  # quita decimales tipo ",00"
    digitos = re.sub(r"\D", "", texto)
    if not digitos:
        raise ErrorExtraccion(f"Monto no reconocido: {texto[:40]!r}")
    valor = int(digitos)
    if valor > 1_000_000_000:
        raise ErrorExtraccion("Monto fuera de rango")
    return valor


class ClienteHTTP:
    """Descarga páginas de forma ética y segura: timeout, User-Agent honesto,
    respeto de robots.txt, límite de tamaño y protección SSRF."""

    def __init__(self, timeout=10, respetar_robots=True):
        self.timeout = timeout
        self.respetar_robots = respetar_robots
        self.sesion = requests.Session()
        self.sesion.headers["User-Agent"] = settings.SCRAPER_USER_AGENT
        self._robots = {}

    def _permitido_por_robots(self, url):
        partes = urlsplit(url)
        base = f"{partes.scheme}://{partes.netloc}"
        if base not in self._robots:
            parser = robotparser.RobotFileParser()
            try:
                r = self.sesion.get(urljoin(base, "/robots.txt"), timeout=self.timeout)
                parser.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                parser.parse([])  # sin robots.txt accesible = sin restricciones declaradas
            self._robots[base] = parser
        return self._robots[base].can_fetch(settings.SCRAPER_USER_AGENT, url)

    def obtener_html(self, url):
        if not es_destino_permitido(url):
            raise ErrorExtraccion("Destino bloqueado por política de seguridad (red interna)")
        if self.respetar_robots and not self._permitido_por_robots(url):
            raise ErrorExtraccion("robots.txt del competidor no permite consultar esta URL")
        try:
            r = self.sesion.get(url, timeout=self.timeout, allow_redirects=False, stream=True)
        except requests.Timeout:
            raise ErrorExtraccion(f"Tiempo de espera agotado ({self.timeout} s)") from None
        except requests.RequestException as exc:
            raise ErrorExtraccion(f"Error de conexión: {exc.__class__.__name__}") from exc
        if r.is_redirect:
            raise ErrorExtraccion(f"La URL redirige (HTTP {r.status_code}); revisar si cambió")
        if r.status_code != 200:
            raise ErrorExtraccion(f"El sitio respondió HTTP {r.status_code}")
        contenido = r.raw.read(TAMANO_MAXIMO_RESPUESTA + 1, decode_content=True)
        if len(contenido) > TAMANO_MAXIMO_RESPUESTA:
            raise ErrorExtraccion("Respuesta demasiado grande")
        return contenido.decode(r.encoding or "utf-8", errors="replace")


class IExtractorPrecios(ABC):
    """Interfaz común (Target del patrón Adapter)."""

    def __init__(self, competidor, cliente_http):
        self.competidor = competidor
        self.cliente_http = cliente_http

    def extraer(self, url):
        html = self.cliente_http.obtener_html(url)
        return self.interpretar(html)

    @abstractmethod
    def interpretar(self, html) -> ResultadoExtraccion:
        """Convierte el HTML del sitio en un ResultadoExtraccion."""


class ExtractorGenerico(IExtractorPrecios):
    """Adaptador configurable con selectores CSS (sirve para la mayoría de tiendas)."""

    def interpretar(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        nodo_precio = sopa.select_one(self.competidor.selector_precio)
        if nodo_precio is None:
            raise ErrorExtraccion(
                f"No se encontró el selector de precio '{self.competidor.selector_precio}' "
                "(¿cambió la estructura del sitio?)"
            )
        precio = convertir_monto(nodo_precio.get("content") or nodo_precio.get_text())
        envio = 0
        if self.competidor.selector_envio:
            nodo_envio = sopa.select_one(self.competidor.selector_envio)
            if nodo_envio is None:
                raise ErrorExtraccion(f"No se encontró el selector de envío '{self.competidor.selector_envio}'")
            envio = convertir_monto(nodo_envio.get("content") or nodo_envio.get_text())
        return ResultadoExtraccion(precio_producto=precio, costo_envio=envio)


class ExtractorJsonLd(IExtractorPrecios):
    """Adaptador para tiendas que publican datos estructurados schema.org/Product.

    Es más robusto que los selectores: no depende del diseño visual del sitio.
    """

    def interpretar(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        for bloque in sopa.find_all("script", type="application/ld+json"):
            try:
                datos = json.loads(bloque.string or "")
            except json.JSONDecodeError:
                continue
            for item in datos if isinstance(datos, list) else [datos]:
                if not isinstance(item, dict) or item.get("@type") != "Product":
                    continue
                oferta = item.get("offers") or {}
                if isinstance(oferta, list):
                    oferta = oferta[0] if oferta else {}
                precio = convertir_monto(oferta.get("price"))
                envio_info = (oferta.get("shippingDetails") or {}).get("shippingRate") or {}
                envio = convertir_monto(envio_info.get("value", 0))
                return ResultadoExtraccion(precio_producto=precio, costo_envio=envio)
        raise ErrorExtraccion("La página no contiene datos JSON-LD de tipo Product")
