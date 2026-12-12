from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from precios.models import PrecioCompetidor, Producto, calcular_brecha_pct
from precios.servicios.comparacion import ServicioComparacionPrecios
from precios.servicios.configuracion import GestorConfiguracion

from .utilidades import configurar, crear_escenario, crear_usuarios


class BrechaTests(TestCase):
    def test_ejemplo_de_la_etapa_1(self):
        self.assertEqual(calcular_brecha_pct(100000, 85000), Decimal("15.00"))
        self.assertEqual(calcular_brecha_pct(100000, 105000), Decimal("-5.00"))
        self.assertIsNone(calcular_brecha_pct(0, 1))


class SingletonTests(TestCase):
    def test_una_sola_instancia_y_una_sola_fila(self):
        self.assertIs(GestorConfiguracion(), GestorConfiguracion())
        GestorConfiguracion().refrescar()
        GestorConfiguracion().refrescar()
        from precios.models import ConfiguracionSistema

        self.assertEqual(ConfiguracionSistema.objects.count(), 1)


class DashboardYReportesTests(TestCase):
    def setUp(self):
        configurar()
        self.tv, self.mapeos = crear_escenario()
        PrecioCompetidor.objects.create(
            mapeo=self.mapeos["Alfa"], precio_producto=80000, costo_envio=5000,
            precio_propio_referencia=100000, brecha_pct=Decimal("15.00"), estado="EXITOSA",
        )
        ServicioComparacionPrecios.invalidar_cache()
        self.client.force_login(crear_usuarios()["lector"])

    def test_dashboard_muestra_brecha_y_riesgo(self):
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Smart TV 55 Pulgadas")
        self.assertContains(r, "$85.000")
        self.assertContains(r, "+15,00 %")
        self.assertEqual(r.context["datos"]["en_riesgo"], 1)

    def test_dashboard_usa_cache_rnf03(self):
        self.client.get(reverse("dashboard"))
        # Con la caché compartida en la base de datos, un acierto cuesta una sola
        # consulta (leer la fila de la caché) en vez de recalcular todo el dashboard.
        with self.assertNumQueries(1):
            ServicioComparacionPrecios().datos_dashboard()

    def test_cache_se_invalida_al_editar_productos(self):
        ServicioComparacionPrecios().datos_dashboard()
        self.client.force_login(crear_usuarios_extra())
        self.client.post(
            reverse("producto_editar", args=[self.tv.pk]),
            {"sku": "TV55", "nombre": "Smart TV 55 (editado)", "precio_propio": 100000, "activo": "on"},
        )
        self.assertEqual(ServicioComparacionPrecios().datos_dashboard()["filas"][0]["nombre"], "Smart TV 55 (editado)")

    def test_exporta_excel(self):
        r = self.client.get(reverse("exportar_excel"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        self.assertTrue(r.content.startswith(b"PK"))  # xlsx = zip

    def test_exporta_pdf(self):
        r = self.client.get(reverse("exportar_pdf"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn("attachment", r["Content-Disposition"])

    def test_detalle_de_producto(self):
        r = self.client.get(reverse("producto_detalle", args=[self.tv.pk]))
        self.assertContains(r, "Historial de capturas")
        self.assertEqual(self.client.get(reverse("producto_detalle", args=[999])).status_code, 404)


class FormulariosTests(TestCase):
    def setUp(self):
        configurar()
        self.client.force_login(crear_usuarios()["admin"])

    def test_crear_producto_normaliza_sku(self):
        r = self.client.post(reverse("producto_nuevo"), {"sku": " ab-1 ", "nombre": "Prod", "precio_propio": 1000, "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Producto.objects.filter(sku="AB-1").exists())

    def test_precio_negativo_rechazado(self):
        r = self.client.post(reverse("producto_nuevo"), {"sku": "X", "nombre": "Prod", "precio_propio": -5})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Producto.objects.exists())

    def test_configuracion_valida_correos(self):
        datos = {"frecuencia_horas": 6, "umbral_alerta_pct": "12", "timeout_segundos": 10,
                 "pausa_entre_peticiones_seg": "1", "errores_para_revision": 3, "correos_alerta": "no-es-correo"}
        r = self.client.post(reverse("configuracion"), datos)
        self.assertContains(r, "Correo inválido")
        datos["correos_alerta"] = "gerente@empresa.cl"
        self.assertEqual(self.client.post(reverse("configuracion"), datos).status_code, 302)
        self.assertEqual(GestorConfiguracion().obtener().frecuencia_horas, 6)


def crear_usuarios_extra():
    from cuentas.roles import ANALISTA

    from .utilidades import crear_usuario

    return crear_usuario("analista2", ANALISTA)
