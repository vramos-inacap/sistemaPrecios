"""Proceso de extracción programada (diagrama de secuencia de la Etapa 1).

RNF-02 Tolerancia a fallos: cada URL se procesa dentro de su propio try/except.
Si un competidor falla (HTTP 500, timeout, HTML distinto), se registra la
captura como "Error de captura" y el bucle SIGUE con los demás.
"""
import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar
from precios.models import EjecucionExtraccion, PrecioCompetidor, ProductoCompetidor, calcular_brecha_pct

from .comparacion import ServicioComparacionPrecios
from .configuracion import GestorConfiguracion
from .extractores import ClienteHTTP, ErrorExtraccion
from .fabrica import ScraperFactory
from .notificadores import NotificadorEmail, NotificadorRegistro

logger = logging.getLogger("precios")

# Una ejecución sin fecha de fin más antigua que esto se considera abandonada
# (por ejemplo, si el proceso se reinició a mitad de camino) y ya no bloquea.
MINUTOS_EJECUCION_ABANDONADA = 30


def ejecutar_en_segundo_plano(funcion):
    """Corre la extracción fuera de la petición web (defecto D-03).

    Antes la extracción manual se hacía dentro de la petición: con muchas URLs
    superaba el límite de 60 s de Gunicorn, el proceso se cortaba y la ejecución
    quedaba a medias. Ahora la petición responde de inmediato y el trabajo sigue
    en un hilo. En las pruebas automatizadas se ejecuta en línea (setting
    EXTRACCION_EN_SEGUNDO_PLANO=False) para poder verificar el resultado.
    """
    if not getattr(settings, "EXTRACCION_EN_SEGUNDO_PLANO", True):
        return funcion()

    def envoltura():
        try:
            funcion()
        except Exception:
            logger.exception("Falló la extracción en segundo plano")
        finally:
            connections.close_all()  # el hilo no debe dejar conexiones abiertas

    threading.Thread(target=envoltura, name="extraccion-manual", daemon=True).start()
    return None


class ServicioExtraccion:
    def __init__(self, fabrica=None, comparador=None, dormir=time.sleep):
        self.config = GestorConfiguracion().refrescar()
        self.fabrica = fabrica or ScraperFactory(
            ClienteHTTP(timeout=self.config.timeout_segundos, respetar_robots=self.config.respetar_robots_txt)
        )
        self.comparador = comparador or ServicioComparacionPrecios(
            [NotificadorEmail(self.config.lista_correos()), NotificadorRegistro()]
        )
        self.dormir = dormir

    @staticmethod
    def hay_ejecucion_en_curso(ahora=None):
        """Candado compartido por todos los procesos (web y planificador), porque vive
        en la base de datos: evita dos extracciones simultáneas (doble clic, o el
        planificador y un usuario al mismo tiempo)."""
        ahora = ahora or timezone.now()
        return EjecucionExtraccion.objects.filter(
            fin__isnull=True, inicio__gte=ahora - timedelta(minutes=MINUTOS_EJECUCION_ABANDONADA)
        ).exists()

    def corresponde_ejecutar(self, ahora=None):
        """¿Ya pasó la frecuencia configurada (6/12/24 h) desde la última ejecución?"""
        ahora = ahora or timezone.now()
        ultima = self.config.ultima_ejecucion
        return ultima is None or ahora - ultima >= timedelta(hours=self.config.frecuencia_horas)

    def mapeos_a_procesar(self):
        return (
            ProductoCompetidor.objects.filter(activo=True, producto__activo=True, competidor__activo=True)
            .select_related("producto", "competidor")
            .order_by("competidor__nombre", "pk")
        )

    def ejecutar(self, origen=EjecucionExtraccion.Origen.PROGRAMADA, usuario=None, request=None, ejecucion=None):
        ejecucion = ejecucion or EjecucionExtraccion.objects.create(origen=origen, usuario=usuario)
        mapeos = list(self.mapeos_a_procesar())
        pausa = float(self.config.pausa_entre_peticiones_seg)
        try:
            for i, mapeo in enumerate(mapeos):
                if i and pausa:
                    self.dormir(pausa)  # cortesía con los sitios: no saturarlos
                ejecucion.total += 1
                try:
                    captura = self._procesar_exitoso(mapeo)
                    ejecucion.exitosas += 1
                    if self.comparador.evaluar_captura(captura):
                        ejecucion.alertas += 1
                except ErrorExtraccion as exc:
                    ejecucion.fallidas += 1
                    self._procesar_error(mapeo, str(exc))
                except Exception as exc:  # fallo inesperado: se registra y se continúa
                    ejecucion.fallidas += 1
                    logger.exception("Error inesperado procesando %s", mapeo)
                    self._procesar_error(mapeo, f"Error interno: {exc.__class__.__name__}")
        finally:
            # Pase lo que pase, la ejecución queda cerrada con sus totales (antes
            # quedaba sin fecha de fin si el proceso se cortaba).
            ejecucion.fin = timezone.now()
            ejecucion.save()
        self.config.ultima_ejecucion = ejecucion.fin
        self.config.save(update_fields=["ultima_ejecucion"])
        ServicioComparacionPrecios.invalidar_cache()
        registrar(
            RegistroAuditoria.Accion.EXTRACCION,
            request=request,
            usuario=usuario,
            objeto=f"ejecución #{ejecucion.pk} ({origen})",
            detalle=f"total={ejecucion.total} exitosas={ejecucion.exitosas} "
            f"fallidas={ejecucion.fallidas} alertas={ejecucion.alertas}",
        )
        return ejecucion

    @transaction.atomic
    def _procesar_exitoso(self, mapeo):
        extractor = self.fabrica.crear(mapeo.competidor)
        resultado = extractor.extraer(mapeo.url)
        precio_propio = mapeo.producto.precio_propio
        captura = PrecioCompetidor.objects.create(
            mapeo=mapeo,
            precio_producto=resultado.precio_producto,
            costo_envio=resultado.costo_envio,
            precio_propio_referencia=precio_propio,
            brecha_pct=calcular_brecha_pct(precio_propio, resultado.precio_total),
            estado=PrecioCompetidor.Estado.EXITOSA,
        )
        mapeo.estado = ProductoCompetidor.Estado.OK
        mapeo.errores_consecutivos = 0
        mapeo.save(update_fields=["estado", "errores_consecutivos"])
        return captura

    def _procesar_error(self, mapeo, motivo):
        PrecioCompetidor.objects.create(
            mapeo=mapeo,
            precio_propio_referencia=mapeo.producto.precio_propio,
            estado=PrecioCompetidor.Estado.ERROR,
            mensaje_error=motivo[:300],
        )
        mapeo.errores_consecutivos += 1
        pasa_a_revision = (
            mapeo.estado != ProductoCompetidor.Estado.REQUIERE_REVISION
            and mapeo.errores_consecutivos >= self.config.errores_para_revision
        )
        if pasa_a_revision:
            mapeo.estado = ProductoCompetidor.Estado.REQUIERE_REVISION
        mapeo.save(update_fields=["estado", "errores_consecutivos"])
        registrar(RegistroAuditoria.Accion.ERROR_CAPTURA, objeto=str(mapeo), detalle=motivo)
        if pasa_a_revision:
            self.comparador.alertar_url_rota(mapeo, motivo)
