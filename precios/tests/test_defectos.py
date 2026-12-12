"""Pruebas de regresión de los defectos corregidos en la Etapa 3 (Paso 9.4).

Cada prueba falla con el código anterior y pasa con la corrección, de modo que
si el defecto vuelve a aparecer el pipeline CI lo detecta.
"""
from datetime import timedelta
from unittest import mock

from django.core.cache import caches
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from precios.forms import MapeoForm
from precios.models import EjecucionExtraccion, Producto
from precios.servicios.extraccion import ServicioExtraccion

from .utilidades import configurar, crear_escenario, crear_usuarios


class D01BloqueoCompartidoEntreProcesos(TestCase):
    """Antes: el contador de intentos vivía en la memoria de cada proceso de Gunicorn."""

    def test_otro_proceso_ve_los_intentos_fallidos(self):
        configurar()
        crear_usuarios()
        caches["default"].clear()
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "lector1", "password": "incorrecta"})
        otro_proceso = caches.create_connection("default")
        self.assertEqual(otro_proceso.get("login-intentos:127.0.0.1:lector1"), 5)


class D03ExtraccionManualEnSegundoPlano(TestCase):
    """Antes: la extracción corría dentro de la petición y Gunicorn la cortaba a los 60 s."""

    def setUp(self):
        configurar()
        crear_escenario()
        self.client.force_login(crear_usuarios()["analista"])

    @override_settings(EXTRACCION_EN_SEGUNDO_PLANO=True)
    def test_la_peticion_responde_sin_esperar_la_extraccion(self):
        with mock.patch("precios.servicios.extraccion.threading.Thread") as hilo:
            r = self.client.post(reverse("ejecutar_extraccion"), follow=True)
        hilo.return_value.start.assert_called_once()  # el trabajo se delegó a un hilo
        self.assertContains(r, "iniciada")
        ejecucion = EjecucionExtraccion.objects.get()
        self.assertIsNone(ejecucion.fin)  # sigue en curso: la petición no esperó
        self.assertContains(r, "en curso")  # el dashboard lo indica

    @override_settings(EXTRACCION_EN_SEGUNDO_PLANO=True)
    def test_doble_clic_no_lanza_dos_extracciones(self):
        with mock.patch("precios.servicios.extraccion.threading.Thread"):
            self.client.post(reverse("ejecutar_extraccion"))
            r = self.client.post(reverse("ejecutar_extraccion"), follow=True)
        self.assertContains(r, "Ya hay una extracción en curso")
        self.assertEqual(EjecucionExtraccion.objects.count(), 1)

    def test_una_ejecucion_abandonada_no_bloquea_para_siempre(self):
        vieja = EjecucionExtraccion.objects.create(origen=EjecucionExtraccion.Origen.MANUAL)
        EjecucionExtraccion.objects.filter(pk=vieja.pk).update(inicio=timezone.now() - timedelta(hours=2))
        self.assertFalse(ServicioExtraccion.hay_ejecucion_en_curso())

    def test_el_hilo_cierra_sus_conexiones_a_la_base_de_datos(self):
        from precios.servicios import extraccion

        with override_settings(EXTRACCION_EN_SEGUNDO_PLANO=True), \
                mock.patch.object(extraccion.threading, "Thread") as hilo, \
                mock.patch.object(extraccion.connections, "close_all") as cerrar:
            extraccion.ejecutar_en_segundo_plano(lambda: None)
            hilo.call_args.kwargs["target"]()  # ejecuta el cuerpo del hilo en este proceso
        cerrar.assert_called_once()


class D04FormularioMuestraTodosLosErrores(TestCase):
    """Antes: si el competidor estaba repetido, el error de dominio de la URL quedaba oculto."""

    def test_url_repetida_y_de_otro_dominio_muestra_ambos_errores(self):
        tv, mapeos = crear_escenario()
        alfa = mapeos["Alfa"].competidor
        form = MapeoForm({"competidor": alfa.pk, "url": "https://otro-dominio.cl/tv", "activo": "on"}, producto=tv)
        self.assertFalse(form.is_valid())
        self.assertIn("competidor", form.errors)
        self.assertIn("url", form.errors)
        self.assertIn("alfa.cl", form.errors["url"][0])

    def test_url_repetida_pero_del_dominio_correcto_muestra_solo_un_error(self):
        tv, mapeos = crear_escenario()
        alfa = mapeos["Alfa"].competidor
        form = MapeoForm({"competidor": alfa.pk, "url": "https://www.alfa.cl/otra", "activo": "on"}, producto=tv)
        self.assertFalse(form.is_valid())
        self.assertEqual(list(form.errors), ["competidor"])

    def test_producto_nuevo_sin_problemas_es_valido(self):
        tv, mapeos = crear_escenario()
        otro = Producto.objects.create(sku="NB", nombre="Notebook", precio_propio=1000)
        form = MapeoForm({"competidor": mapeos["Alfa"].competidor.pk, "url": "https://www.alfa.cl/nb", "activo": "on"},
                         producto=otro)
        self.assertTrue(form.is_valid(), form.errors)


class D07D08HallazgosDeOwaspZap(TestCase):
    """Hallazgos del escaneo OWASP ZAP inicial (riesgo bajo e informativo)."""

    def test_cookie_csrf_con_httponly(self):
        r = self.client.get(reverse("login"))
        self.assertTrue(r.cookies["csrftoken"]["httponly"])

    def test_paginas_con_sesion_no_se_guardan_en_cache(self):
        configurar()
        self.client.force_login(crear_usuarios()["lector"])
        for nombre in ["dashboard", "alertas", "exportar_excel"]:
            self.assertIn("no-store", self.client.get(reverse(nombre))["Cache-Control"], nombre)
