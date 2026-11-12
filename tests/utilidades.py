"""Datos y dobles de prueba compartidos."""
from decimal import Decimal

from django.contrib.auth.models import Group, User

from cuentas.roles import ADMINISTRADOR, ANALISTA, LECTOR
from precios.models import Competidor, Producto, ProductoCompetidor
from precios.servicios.configuracion import GestorConfiguracion
from precios.servicios.extractores import ErrorExtraccion

CLAVE = "ClaveDePrueba2026"


def html_tienda(precio, envio):
    return f'<html><body><span class="precio">${precio:,}</span><span class="envio">${envio:,}</span></body></html>'.replace(",", ".")


class ClienteHTTPFalso:
    """Reemplaza la red: cada URL devuelve un HTML fijo o lanza una excepción."""

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.consultadas = []

    def obtener_html(self, url):
        self.consultadas.append(url)
        respuesta = self.respuestas[url]
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def configurar(umbral="10.00", correos="gerente@empresa.cl", errores_para_revision=3):
    gestor = GestorConfiguracion()
    config = gestor.refrescar()
    config.umbral_alerta_pct = Decimal(umbral)
    config.correos_alerta = correos
    config.pausa_entre_peticiones_seg = Decimal("0")
    config.errores_para_revision = errores_para_revision
    config.ultima_ejecucion = None
    return gestor.guardar(config)


def crear_competidor(nombre, dominio=None):
    return Competidor.objects.create(
        nombre=nombre,
        dominio=dominio or f"{nombre.lower()}.cl",
        selector_precio=".precio",
        selector_envio=".envio",
    )


def crear_escenario():
    """Smart TV 55" con precio propio $100.000 y tres competidores (Etapa 1)."""
    tv = Producto.objects.create(sku="TV55", nombre="Smart TV 55 Pulgadas", precio_propio=100000)
    mapeos = {}
    for nombre in ["Alfa", "Beta", "Gamma"]:
        comp = crear_competidor(nombre)
        mapeos[nombre] = ProductoCompetidor.objects.create(
            producto=tv, competidor=comp, url=f"https://www.{nombre.lower()}.cl/tv55"
        )
    return tv, mapeos


def crear_usuario(nombre, rol):
    usuario = User.objects.create_user(nombre, f"{nombre}@empresa.cl", CLAVE)
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    return usuario


def crear_usuarios():
    return {
        "admin": crear_usuario("admin1", ADMINISTRADOR),
        "analista": crear_usuario("analista1", ANALISTA),
        "lector": crear_usuario("lector1", LECTOR),
    }


__all__ = ["ErrorExtraccion"]
