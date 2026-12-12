"""Pruebas de integración (Paso 9.1): varios componentes reales trabajando juntos
con la base de datos: servicios, ORM, restricciones de MySQL/SQLite, correo,
auditoría, caché compartida y el comando del planificador."""
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.cache import cache, caches
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase

from auditoria.models import RegistroAuditoria
from precios.models import Alerta, EjecucionExtraccion, PrecioCompetidor, ProductoCompetidor
from precios.servicios.comparacion import CLAVE_CACHE_DASHBOARD, ServicioComparacionPrecios
from precios.servicios.extraccion import ServicioExtraccion
from precios.servicios.fabrica import ScraperFactory

from .utilidades import ClienteHTTPFalso, configurar, crear_escenario, html_tienda


def cliente_falso(respuestas):
    """Reemplaza ClienteHTTP dentro del servicio, como si la red respondiera."""
    falso = ClienteHTTPFalso(respuestas)
    return mock.patch("precios.servicios.extraccion.ClienteHTTP", lambda **kwargs: falso)


class ComandoPlanificadorTests(TestCase):
    """El comando `ejecutar_extraccion` integra frecuencia, servicio, BD y auditoría."""

    def setUp(self):
        configurar()
        self.tv, self.mapeos = crear_escenario()
        self.respuestas = {m.url: html_tienda(99990, 0) for m in self.mapeos.values()}

    def test_forzar_ejecuta_y_deja_todo_registrado(self):
        salida = StringIO()
        with cliente_falso(self.respuestas):
            call_command("ejecutar_extraccion", "--forzar", stdout=salida)
        self.assertIn("3 exitosas", salida.getvalue())
        ejecucion = EjecucionExtraccion.objects.get()
        self.assertEqual(ejecucion.origen, EjecucionExtraccion.Origen.PROGRAMADA)
        self.assertIsNotNone(ejecucion.fin)
        self.assertEqual(PrecioCompetidor.objects.count(), 3)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=RegistroAuditoria.Accion.EXTRACCION).exists())

    def test_respeta_la_frecuencia_configurada(self):
        with cliente_falso(self.respuestas):
            call_command("ejecutar_extraccion", "--forzar", stdout=StringIO())
            salida = StringIO()
            call_command("ejecutar_extraccion", stdout=salida)  # recién ejecutado: aún no toca
        self.assertIn("Aún no corresponde", salida.getvalue())
        self.assertEqual(EjecucionExtraccion.objects.count(), 1)

    def test_no_se_superpone_con_otra_ejecucion_en_curso(self):
        EjecucionExtraccion.objects.create(origen=EjecucionExtraccion.Origen.MANUAL)  # sin fin = en curso
        salida = StringIO()
        call_command("ejecutar_extraccion", "--forzar", stdout=salida)
        self.assertIn("otra extracción en curso", salida.getvalue())
        self.assertEqual(EjecucionExtraccion.objects.count(), 1)


class ServiciosYBaseDeDatosTests(TestCase):
    def setUp(self):
        configurar(correos="gerente@empresa.cl")
        self.tv, self.mapeos = crear_escenario()

    def servicio(self, respuestas, **kwargs):
        return ServicioExtraccion(fabrica=ScraperFactory(ClienteHTTPFalso(respuestas)), dormir=lambda s: None, **kwargs)

    def test_fallo_del_servidor_de_correo_no_detiene_la_extraccion(self):
        respuestas = {m.url: html_tienda(80000, 0) for m in self.mapeos.values()}
        with mock.patch("precios.servicios.notificadores.send_mail", side_effect=ConnectionRefusedError("SMTP caído")):
            ejecucion = self.servicio(respuestas).ejecutar()
        self.assertEqual(ejecucion.exitosas, 3)
        self.assertEqual(Alerta.objects.count(), 3)  # la alerta queda guardada...
        self.assertFalse(Alerta.objects.filter(enviada=True).exists())  # ...pero marcada como no enviada

    def test_la_alerta_no_se_repite_si_el_precio_no_cambia(self):
        respuestas = {m.url: html_tienda(80000, 0) for m in self.mapeos.values()}
        self.servicio(respuestas).ejecutar()
        self.servicio(respuestas).ejecutar()
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.BRECHA).count(), 3)
        self.assertEqual(len(mail.outbox), 3)

    def test_la_ejecucion_siempre_queda_cerrada(self):
        """Aunque algo inesperado corte el ciclo, la ejecución queda con fecha de fin."""
        respuestas = {m.url: html_tienda(99990, 0) for m in self.mapeos.values()}

        def dormir_que_falla(segundos):
            raise RuntimeError("proceso interrumpido")

        config = configurar()
        config.pausa_entre_peticiones_seg = 1
        config.save()
        servicio = ServicioExtraccion(fabrica=ScraperFactory(ClienteHTTPFalso(respuestas)), dormir=dormir_que_falla)
        with self.assertRaises(RuntimeError):
            servicio.ejecutar()
        ejecucion = EjecucionExtraccion.objects.get()
        self.assertIsNotNone(ejecucion.fin)
        self.assertEqual(ejecucion.total, 1)

    def test_restriccion_de_bd_impide_captura_exitosa_incompleta(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PrecioCompetidor.objects.create(
                mapeo=self.mapeos["Alfa"], estado=PrecioCompetidor.Estado.EXITOSA, precio_propio_referencia=100000
            )

    def test_restriccion_de_bd_impide_dos_urls_del_mismo_competidor(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductoCompetidor.objects.create(
                producto=self.tv, competidor=self.mapeos["Alfa"].competidor, url="https://www.alfa.cl/otra"
            )

    def test_borrar_un_competidor_con_urls_esta_protegido(self):
        from django.db.models import ProtectedError

        with self.assertRaises(ProtectedError):
            self.mapeos["Alfa"].competidor.delete()


class CacheCompartidaTests(TestCase):
    """La caché vive en la tabla `cache_sistema`: todos los procesos ven lo mismo."""

    def test_el_dashboard_queda_guardado_en_la_base_de_datos(self):
        configurar()
        crear_escenario()
        ServicioComparacionPrecios().datos_dashboard()
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM cache_sistema")
            self.assertEqual(cursor.fetchone()[0], 1)

    def test_otro_proceso_ve_la_invalidacion(self):
        configurar()
        crear_escenario()
        ServicioComparacionPrecios().datos_dashboard()
        otro_proceso = caches.create_connection("default")  # instancia independiente del backend
        self.assertIsNotNone(otro_proceso.get(CLAVE_CACHE_DASHBOARD))
        ServicioComparacionPrecios.invalidar_cache()
        self.assertIsNone(otro_proceso.get(CLAVE_CACHE_DASHBOARD))

    def test_los_datos_expiran(self):
        cache.set("prueba", "valor", timeout=-1)
        self.assertIsNone(cache.get("prueba"))
