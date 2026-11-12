"""Pruebas automatizadas de los criterios de aceptación (Given-When-Then) de la Etapa 1."""
from decimal import Decimal

from django.core import mail
from django.test import TestCase

from auditoria.models import RegistroAuditoria
from precios.models import Alerta, PrecioCompetidor, ProductoCompetidor
from precios.servicios.extraccion import ServicioExtraccion
from precios.servicios.fabrica import ScraperFactory

from .utilidades import ClienteHTTPFalso, ErrorExtraccion, configurar, crear_escenario, html_tienda


def servicio_con(respuestas):
    return ServicioExtraccion(fabrica=ScraperFactory(ClienteHTTPFalso(respuestas)), dormir=lambda s: None)


class CriterioFuncional1ExtraccionDesglosada(TestCase):
    def test_registra_precio_y_envio_por_separado_con_estado_exitosa(self):
        # Given: el analista configuró la URL de un competidor para "Smart TV 55 Pulgadas"
        configurar()
        tv, mapeos = crear_escenario()
        respuestas = {m.url: html_tienda(95990, 4990) for m in mapeos.values()}
        # When: el planificador ejecuta el scraping programado
        ejecucion = servicio_con(respuestas).ejecutar()
        # Then: se registra PrecioCompetidor separando precioProducto y costoEnvio
        captura = PrecioCompetidor.objects.filter(mapeo=mapeos["Alfa"]).get()
        self.assertEqual(captura.precio_producto, 95990)
        self.assertEqual(captura.costo_envio, 4990)
        self.assertEqual(captura.precio_total, 100980)
        # AND: estado Exitosa con marca de tiempo
        self.assertEqual(captura.estado, PrecioCompetidor.Estado.EXITOSA)
        self.assertIsNotNone(captura.fecha_captura)
        self.assertEqual(ejecucion.exitosas, 3)
        mapeos["Alfa"].refresh_from_db()
        self.assertEqual(mapeos["Alfa"].estado, ProductoCompetidor.Estado.OK)

    def test_la_brecha_se_calcula_sobre_el_precio_total_con_envio(self):
        configurar()
        tv, mapeos = crear_escenario()
        respuestas = {m.url: html_tienda(50000, 15000) for m in mapeos.values()}
        tv.precio_propio = 60000
        tv.save()
        servicio_con(respuestas).ejecutar()
        captura = PrecioCompetidor.objects.filter(mapeo=mapeos["Alfa"]).get()
        # Sin envío el competidor parecería 16,67 % más barato; con envío es 8,33 % MÁS CARO.
        self.assertEqual(captura.brecha_pct, Decimal("-8.33"))


class CriterioFuncional2AlertaPorUmbral(TestCase):
    def setUp(self):
        # Given: umbral 10 % y precio base propio $100.000
        configurar(umbral="10.00", correos="gerente.pricing@empresa.cl")
        self.tv, self.mapeos = crear_escenario()
        self.respuestas = {m.url: html_tienda(99990, 0) for m in self.mapeos.values()}

    def test_competidor_baja_a_85000_dispara_correo_y_registro(self):
        # When: el bot detecta que un competidor bajó el precio total a $85.000 (brecha 15 %)
        self.respuestas[self.mapeos["Beta"].url] = html_tienda(80000, 5000)
        ejecucion = servicio_con(self.respuestas).ejecutar()
        # Then: ServicioComparacionPrecios detecta que supera el umbral
        alerta = Alerta.objects.get(tipo=Alerta.Tipo.BRECHA)
        self.assertEqual(alerta.brecha_pct, Decimal("15.00"))
        self.assertEqual(alerta.umbral_pct, Decimal("10.00"))
        self.assertEqual(alerta.mapeo, self.mapeos["Beta"])
        self.assertEqual(ejecucion.alertas, 1)
        # AND: NotificadorEmail envía la alerta al Gerente de Pricing ...
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["gerente.pricing@empresa.cl"])
        self.assertIn("15,00 %", mail.outbox[0].body)
        self.assertTrue(alerta.enviada)
        # ... y se registra la notificación en el log del sistema
        self.assertTrue(RegistroAuditoria.objects.filter(accion=RegistroAuditoria.Accion.ALERTA).exists())

    def test_brecha_bajo_el_umbral_no_alerta(self):
        self.respuestas[self.mapeos["Beta"].url] = html_tienda(92000, 0)  # 8 %
        servicio_con(self.respuestas).ejecutar()
        self.assertFalse(Alerta.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_no_repite_la_alerta_si_el_precio_no_cambia(self):
        self.respuestas[self.mapeos["Beta"].url] = html_tienda(80000, 5000)
        servicio_con(self.respuestas).ejecutar()
        servicio_con(self.respuestas).ejecutar()
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.BRECHA).count(), 1)

    def test_umbral_propio_del_producto_tiene_prioridad(self):
        self.tv.umbral_alerta_pct = Decimal("20.00")
        self.tv.save()
        self.respuestas[self.mapeos["Beta"].url] = html_tienda(80000, 5000)  # 15 % < 20 %
        servicio_con(self.respuestas).ejecutar()
        self.assertFalse(Alerta.objects.exists())


class CriterioNoFuncional1Resiliencia(TestCase):
    def setUp(self):
        configurar(errores_para_revision=2)
        self.tv, self.mapeos = crear_escenario()

    def _respuestas_con_fallas(self):
        return {
            self.mapeos["Alfa"].url: ErrorExtraccion("El sitio respondió HTTP 500"),
            self.mapeos["Beta"].url: ErrorExtraccion("Tiempo de espera agotado (10 s)"),
            self.mapeos["Gamma"].url: html_tienda(97990, 0),
        }

    def test_http_500_y_timeout_no_detienen_el_bucle(self):
        # Given: un competidor con HTTP 500 y otro con timeout
        cliente = ClienteHTTPFalso(self._respuestas_con_fallas())
        servicio = ServicioExtraccion(fabrica=ScraperFactory(cliente), dormir=lambda s: None)
        # When: se ejecuta el bucle de extracción
        ejecucion = servicio.ejecutar()
        # Then: los adaptadores defectuosos quedan como "Error de captura" ...
        errores = PrecioCompetidor.objects.filter(estado=PrecioCompetidor.Estado.ERROR)
        self.assertEqual(errores.count(), 2)
        self.assertIn("HTTP 500", errores.get(mapeo=self.mapeos["Alfa"]).mensaje_error)
        # ... y el evento queda en el log de auditoría
        self.assertEqual(RegistroAuditoria.objects.filter(accion=RegistroAuditoria.Accion.ERROR_CAPTURA).count(), 2)
        # AND: el bucle continuó con los demás competidores
        self.assertEqual(len(cliente.consultadas), 3)
        self.assertEqual((ejecucion.total, ejecucion.exitosas, ejecucion.fallidas), (3, 1, 2))
        self.assertTrue(PrecioCompetidor.objects.filter(mapeo=self.mapeos["Gamma"], estado="EXITOSA").exists())

    def test_error_inesperado_tampoco_detiene_el_proceso(self):
        respuestas = self._respuestas_con_fallas()
        respuestas[self.mapeos["Alfa"].url] = RuntimeError("bug imprevisto")
        ejecucion = servicio_con(respuestas).ejecutar()
        self.assertEqual(ejecucion.exitosas, 1)
        self.assertIn("Error interno", PrecioCompetidor.objects.get(mapeo=self.mapeos["Alfa"]).mensaje_error)

    def test_errores_consecutivos_marcan_la_url_para_revision_y_avisan(self):
        servicio_con(self._respuestas_con_fallas()).ejecutar()
        servicio_con(self._respuestas_con_fallas()).ejecutar()
        self.mapeos["Alfa"].refresh_from_db()
        self.assertEqual(self.mapeos["Alfa"].estado, ProductoCompetidor.Estado.REQUIERE_REVISION)
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.URL_ROTA).count(), 2)
        # Una tercera falla no repite el aviso
        servicio_con(self._respuestas_con_fallas()).ejecutar()
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.URL_ROTA).count(), 2)

    def test_una_captura_exitosa_recupera_la_url(self):
        servicio_con(self._respuestas_con_fallas()).ejecutar()
        servicio_con({m.url: html_tienda(99000, 0) for m in self.mapeos.values()}).ejecutar()
        self.mapeos["Alfa"].refresh_from_db()
        self.assertEqual(self.mapeos["Alfa"].estado, ProductoCompetidor.Estado.OK)
        self.assertEqual(self.mapeos["Alfa"].errores_consecutivos, 0)
