"""Pruebas de sistema (Paso 9.1): recorren el sistema completo como lo haría una
persona, a través de HTTP (login, formularios con CSRF, vistas, plantillas), más
pruebas de rendimiento sobre un volumen de datos realista."""
import io
import time
from unittest import mock


from django.core import mail
from django.test import Client, TestCase, tag
from django.urls import reverse
from openpyxl import load_workbook

from precios.models import Alerta, Competidor, EjecucionExtraccion, PrecioCompetidor, Producto, ProductoCompetidor
from precios.servicios.comparacion import ServicioComparacionPrecios

from .utilidades import CLAVE, ClienteHTTPFalso, configurar, crear_usuarios, html_tienda

# Las métricas de rendimiento se acumulan aquí y se imprimen al final (reporte de pruebas).
METRICAS = {}


def iniciar_sesion(usuario):
    """Login real por el formulario, con token CSRF verificado."""
    cliente = Client(enforce_csrf_checks=True)
    pagina = cliente.get(reverse("login"))
    token = pagina.cookies["csrftoken"].value
    r = cliente.post(reverse("login"), {"username": usuario, "password": CLAVE, "csrfmiddlewaretoken": token})
    assert r.status_code == 302, r.status_code
    return cliente


def enviar(cliente, url, datos=None):
    """POST con el token CSRF vigente, como lo hace el navegador."""
    datos = dict(datos or {}, csrfmiddlewaretoken=cliente.cookies["csrftoken"].value)
    return cliente.post(url, datos)


class FlujoCompletoTests(TestCase):
    """Caso de uso principal de punta a punta, con los tres roles."""

    def setUp(self):
        configurar(correos="gerente.pricing@empresa.cl")
        crear_usuarios()

    def test_de_la_configuracion_a_la_alerta_y_el_reporte(self):
        # 1. El Administrador registra al competidor
        admin = iniciar_sesion("admin1")
        r = enviar(admin, reverse("competidor_nuevo"), {
            "nombre": "Tienda Sur", "dominio": "tiendasur.cl", "tipo_extractor": "generico",
            "selector_precio": ".precio", "selector_envio": ".envio", "activo": "on",
        })
        self.assertEqual(r.status_code, 302)
        competidor = Competidor.objects.get(nombre="Tienda Sur")

        # 2. El Analista crea el producto y mapea la URL del competidor (RF-01)
        analista = iniciar_sesion("analista1")
        enviar(analista, reverse("producto_nuevo"), {"sku": "nb-15", "nombre": "Notebook 15", "precio_propio": 500000, "activo": "on"})
        producto = Producto.objects.get(sku="NB-15")
        enviar(analista, reverse("mapeo_nuevo", args=[producto.pk]),
               {"competidor": competidor.pk, "url": "https://www.tiendasur.cl/notebook-15", "activo": "on"})
        mapeo = ProductoCompetidor.objects.get(producto=producto)
        self.assertEqual(mapeo.estado, ProductoCompetidor.Estado.PENDIENTE)

        # 3. El Analista ejecuta la extracción manual (RF-02); la red se simula
        falso = ClienteHTTPFalso({mapeo.url: html_tienda(420000, 5000)})
        with mock.patch("precios.servicios.extraccion.ClienteHTTP", lambda **kw: falso):
            r = enviar(analista, reverse("ejecutar_extraccion"))
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
        ejecucion = EjecucionExtraccion.objects.get()
        self.assertEqual((ejecucion.exitosas, ejecucion.fallidas), (1, 0))

        # 4. El dashboard muestra la brecha (RF-03): 500.000 vs 425.000 = 15 %
        r = analista.get(reverse("dashboard"))
        self.assertContains(r, "Notebook 15")
        self.assertContains(r, "$425.000")

        # 5. Se generó la alerta y el correo al Gerente de Pricing (RF-04)
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.BRECHA).count(), 1)
        self.assertEqual(mail.outbox[0].to, ["gerente.pricing@empresa.cl"])

        # 6. El Lector (Gerente de Pricing) consulta y exporta, pero no puede modificar (RF-05)
        lector = iniciar_sesion("lector1")
        self.assertContains(lector.get(reverse("alertas")), "Notebook 15")
        excel = lector.get(reverse("exportar_excel"))
        hoja = load_workbook(io.BytesIO(excel.content)).active
        self.assertIn("NB-15", [c.value for c in hoja["A"]] + [c.value for c in hoja["B"]])
        self.assertEqual(enviar(lector, reverse("producto_editar", args=[producto.pk]), {"nombre": "x"}).status_code, 403)

        # 7. Cierre de sesión (solo por POST)
        r = enviar(lector, reverse("logout"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(lector.get(reverse("dashboard")).status_code, 302)

    def test_sitio_caido_no_interrumpe_y_la_url_pasa_a_revision(self):
        competidor = Competidor.objects.create(nombre="Caida", dominio="caida.cl", selector_precio=".precio")
        producto = Producto.objects.create(sku="P1", nombre="Producto 1", precio_propio=10000)
        mapeo = ProductoCompetidor.objects.create(producto=producto, competidor=competidor, url="https://caida.cl/p1")
        from precios.servicios.extractores import ErrorExtraccion

        falso = ClienteHTTPFalso({mapeo.url: ErrorExtraccion("HTTP 500")})
        analista = iniciar_sesion("analista1")
        with mock.patch("precios.servicios.extraccion.ClienteHTTP", lambda **kw: falso):
            for _ in range(3):
                enviar(analista, reverse("ejecutar_extraccion"))
        mapeo.refresh_from_db()
        self.assertEqual(mapeo.estado, ProductoCompetidor.Estado.REQUIERE_REVISION)
        self.assertEqual(Alerta.objects.filter(tipo=Alerta.Tipo.URL_ROTA).count(), 1)
        self.assertEqual(analista.get(reverse("dashboard")).status_code, 200)


@tag("rendimiento")
class RendimientoTests(TestCase):
    """RNF-03: el dashboard debe responder en menos de 2 segundos.

    Etiqueta "rendimiento": en el pipeline se ejecutan aparte y sin medir cobertura,
    porque la instrumentación de coverage hace el código ~10 veces más lento.

    Volumen: 200 productos x 4 competidores x 5 capturas = 4.000 capturas.
    """

    PRODUCTOS, COMPETIDORES, CAPTURAS = 200, 4, 5

    @classmethod
    def setUpTestData(cls):
        configurar()
        cls.usuario = crear_usuarios()["lector"]
        competidores = [Competidor.objects.create(nombre=f"C{i}", dominio=f"c{i}.cl", selector_precio=".p")
                        for i in range(cls.COMPETIDORES)]
        # MySQL no devuelve los id después de bulk_create (SQLite y PostgreSQL sí),
        # por eso se vuelven a leer los objetos desde la base de datos.
        Producto.objects.bulk_create(
            Producto(sku=f"SKU{i:04d}", nombre=f"Producto {i}", precio_propio=100000 + i) for i in range(cls.PRODUCTOS)
        )
        productos = list(Producto.objects.filter(sku__startswith="SKU"))
        ProductoCompetidor.objects.bulk_create(
            ProductoCompetidor(producto=p, competidor=c, url=f"https://{c.dominio}/{p.sku}", estado="OK")
            for p in productos for c in competidores
        )
        mapeos = list(ProductoCompetidor.objects.filter(producto__in=productos))
        PrecioCompetidor.objects.bulk_create(
            PrecioCompetidor(mapeo=m, precio_producto=90000 + k * 1000, costo_envio=3990, precio_propio_referencia=100000,
                             brecha_pct=5, estado="EXITOSA")
            for m in mapeos for k in range(cls.CAPTURAS)
        )

    def setUp(self):
        ServicioComparacionPrecios.invalidar_cache()
        self.client.force_login(self.usuario)

    def medir(self, nombre, funcion, repeticiones=5):
        tiempos = []
        for _ in range(repeticiones):
            inicio = time.perf_counter()
            funcion()
            tiempos.append(time.perf_counter() - inicio)
        METRICAS[nombre] = (min(tiempos) * 1000, sum(tiempos) / len(tiempos) * 1000, max(tiempos) * 1000)
        return max(tiempos)

    def test_dashboard_sin_cache_bajo_2_segundos(self):
        def sin_cache():
            ServicioComparacionPrecios.invalidar_cache()
            self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

        self.assertLess(self.medir("Dashboard sin caché (800 URLs)", sin_cache), 2.0)

    def test_dashboard_con_cache_bajo_2_segundos(self):
        self.client.get(reverse("dashboard"))
        peor = self.medir("Dashboard con caché (800 URLs)", lambda: self.client.get(reverse("dashboard")), 20)
        self.assertLess(peor, 2.0)

    def test_consultas_no_crecen_con_los_datos(self):
        """Detecta el problema N+1: el número de consultas no depende de la cantidad de productos."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as consultas:
            ServicioComparacionPrecios().datos_dashboard()
        METRICAS["Consultas SQL para armar el dashboard"] = (len(consultas),) * 3
        self.assertLessEqual(len(consultas), 10)

    def test_exportar_excel_y_pdf(self):
        self.assertLess(self.medir("Exportar Excel (200 productos)", lambda: self.client.get(reverse("exportar_excel")), 3), 5.0)
        self.assertLess(self.medir("Exportar PDF (200 productos)", lambda: self.client.get(reverse("exportar_pdf")), 3), 5.0)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        if METRICAS:
            print("\n=== Métricas de rendimiento (ms: mínimo / promedio / máximo) ===")
            for nombre, valores in METRICAS.items():
                print(f"  {nombre}: " + " / ".join(f"{v:.0f}" for v in valores))



