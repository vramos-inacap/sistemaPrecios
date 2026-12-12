"""ServicioComparacionPrecios: calcula brechas, decide alertas y arma el dashboard.

Es el "sujeto" del patrón Observer.
"""
from django.conf import settings
from django.core.cache import cache
from django.db.models import OuterRef, Prefetch, Subquery

from precios.models import Alerta, PrecioCompetidor, Producto, ProductoCompetidor

from .configuracion import GestorConfiguracion

CLAVE_CACHE_DASHBOARD = "dashboard:datos:v1"


def _fmt_pct(valor):
    return f"{valor:.2f}".replace(".", ",")


class ServicioComparacionPrecios:
    def __init__(self, observadores=None):
        self._observadores = list(observadores or [])

    # --- Observer ------------------------------------------------------------
    def suscribir(self, observador):
        self._observadores.append(observador)

    def desuscribir(self, observador):
        self._observadores.remove(observador)

    def notificar(self, alerta):
        for observador in self._observadores:
            observador.actualizar(alerta)

    # --- Reglas de negocio ---------------------------------------------------
    @staticmethod
    def umbral_para(producto):
        if producto.umbral_alerta_pct is not None:
            return producto.umbral_alerta_pct
        return GestorConfiguracion().obtener().umbral_alerta_pct

    def evaluar_captura(self, captura):
        """RF-04: si el competidor queda más barato que el umbral, genera alerta.

        Para no enviar el mismo correo en cada ejecución, solo alerta cuando el
        precio total del competidor cambió respecto de la captura exitosa anterior
        (o es la primera captura).
        """
        if captura.estado != PrecioCompetidor.Estado.EXITOSA or captura.brecha_pct is None:
            return None
        umbral = self.umbral_para(captura.mapeo.producto)
        if captura.brecha_pct <= umbral:
            return None
        anterior = (
            PrecioCompetidor.objects.filter(mapeo=captura.mapeo, estado=PrecioCompetidor.Estado.EXITOSA)
            .exclude(pk=captura.pk)
            .order_by("-fecha_captura", "-pk")
            .first()
        )
        if anterior and anterior.precio_total == captura.precio_total and anterior.brecha_pct > umbral:
            return None  # ya se alertó por este mismo precio
        alerta = Alerta.objects.create(
            mapeo=captura.mapeo,
            captura=captura,
            tipo=Alerta.Tipo.BRECHA,
            brecha_pct=captura.brecha_pct,
            umbral_pct=umbral,
            mensaje=(
                f"{captura.mapeo.competidor} vende '{captura.mapeo.producto.nombre}' "
                f"{_fmt_pct(captura.brecha_pct)} % más barato (umbral {_fmt_pct(umbral)} %)."
            ),
        )
        self.notificar(alerta)
        return alerta

    def alertar_url_rota(self, mapeo, motivo):
        alerta = Alerta.objects.create(
            mapeo=mapeo,
            tipo=Alerta.Tipo.URL_ROTA,
            mensaje=f"La URL de {mapeo.competidor} para '{mapeo.producto.nombre}' requiere revisión: {motivo}"[:300],
        )
        self.notificar(alerta)
        return alerta

    # --- Dashboard (RF-03 visualización, RNF-03 < 2 s con caché) -------------
    @staticmethod
    def invalidar_cache():
        cache.delete(CLAVE_CACHE_DASHBOARD)

    def datos_dashboard(self):
        datos = cache.get(CLAVE_CACHE_DASHBOARD)
        if datos is None:
            datos = self._calcular_dashboard()
            cache.set(CLAVE_CACHE_DASHBOARD, datos, settings.DASHBOARD_CACHE_SEGUNDOS)
        return datos

    def _calcular_dashboard(self):
        # Defecto D-05 (N+1): antes se hacía una consulta por cada URL para buscar su
        # última captura (808 consultas con 800 URLs). Ahora la última captura exitosa
        # de cada URL se obtiene con una subconsulta y se cargan todas de una vez:
        # el número de consultas ya no crece con el catálogo.
        ultima_exitosa = (
            PrecioCompetidor.objects.filter(mapeo=OuterRef("pk"), estado=PrecioCompetidor.Estado.EXITOSA)
            .order_by("-fecha_captura", "-pk")
            .values("pk")[:1]
        )
        mapeos = (
            ProductoCompetidor.objects.filter(activo=True)
            .select_related("competidor")
            .annotate(ultima_id=Subquery(ultima_exitosa))
        )
        productos = list(Producto.objects.filter(activo=True).prefetch_related(Prefetch("mapeos", queryset=mapeos)))
        ids = [m.ultima_id for p in productos for m in p.mapeos.all() if m.ultima_id]
        capturas = PrecioCompetidor.objects.in_bulk(ids)
        filas = []
        for producto in productos:
            umbral = self.umbral_para(producto)
            competidores = []
            for mapeo in producto.mapeos.all():
                ultima = capturas.get(mapeo.ultima_id)
                competidores.append(
                    {
                        "mapeo_id": mapeo.pk,
                        "competidor": mapeo.competidor.nombre,
                        "url": mapeo.url,
                        "estado_url": mapeo.estado,
                        "estado_url_texto": mapeo.get_estado_display(),
                        "precio_producto": ultima.precio_producto if ultima else None,
                        "costo_envio": ultima.costo_envio if ultima else None,
                        "precio_total": ultima.precio_total if ultima else None,
                        "brecha_pct": ultima.brecha_pct if ultima else None,
                        "fecha": ultima.fecha_captura if ultima else None,
                        "supera_umbral": bool(ultima and ultima.brecha_pct is not None and ultima.brecha_pct > umbral),
                    }
                )
            con_precio = [c for c in competidores if c["precio_total"] is not None]
            mejor = min(con_precio, key=lambda c: c["precio_total"]) if con_precio else None
            filas.append(
                {
                    "producto_id": producto.pk,
                    "sku": producto.sku,
                    "nombre": producto.nombre,
                    "precio_propio": producto.precio_propio,
                    "umbral": umbral,
                    "competidores": competidores,
                    "mejor_competidor": mejor,
                    "en_riesgo": any(c["supera_umbral"] for c in competidores),
                    "urls_con_problema": sum(c["estado_url"] == ProductoCompetidor.Estado.REQUIERE_REVISION for c in competidores),
                }
            )
        return {
            "filas": filas,
            "total_productos": len(filas),
            "en_riesgo": sum(f["en_riesgo"] for f in filas),
            "urls_con_problema": sum(f["urls_con_problema"] for f in filas),
        }
