from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from precios.models import Competidor
from precios.servicios.extractores import (
    ClienteHTTP,
    ErrorExtraccion,
    ExtractorGenerico,
    ExtractorJsonLd,
    convertir_monto,
)
from precios.servicios.fabrica import ScraperFactory
from precios.validadores import es_destino_permitido


class ConvertirMontoTests(SimpleTestCase):
    def test_formatos_chilenos(self):
        self.assertEqual(convertir_monto("$1.299.990"), 1299990)
        self.assertEqual(convertir_monto(" $ 5.990,00 "), 5990)
        self.assertEqual(convertir_monto("Envío gratis"), 0)
        self.assertEqual(convertir_monto(85000), 85000)

    def test_textos_invalidos(self):
        for texto in ["", "consultar", None]:
            with self.assertRaises(ErrorExtraccion):
                convertir_monto(texto)


class AdaptadoresTests(SimpleTestCase):
    def competidor(self, **kw):
        datos = {"selector_precio": ".precio", "selector_envio": ".envio", "tipo_extractor": "generico"}
        datos.update(kw)
        return SimpleNamespace(**datos)

    def test_generico_lee_selectores(self):
        html = '<p class="precio">$95.990</p><p class="envio">Gratis</p>'
        r = ExtractorGenerico(self.competidor(), None).interpretar(html)
        self.assertEqual((r.precio_producto, r.costo_envio, r.precio_total), (95990, 0, 95990))

    def test_generico_detecta_cambio_de_estructura(self):
        with self.assertRaisesMessage(ErrorExtraccion, "cambió la estructura"):
            ExtractorGenerico(self.competidor(), None).interpretar("<p class='nuevo-precio'>$1</p>")

    def test_json_ld(self):
        html = """<script type="application/ld+json">{"@type":"Product","offers":{"price":"104990",
        "shippingDetails":{"shippingRate":{"value":3990}}}}</script>"""
        r = ExtractorJsonLd(self.competidor(), None).interpretar(html)
        self.assertEqual((r.precio_producto, r.costo_envio), (104990, 3990))

    def test_json_ld_ausente(self):
        with self.assertRaises(ErrorExtraccion):
            ExtractorJsonLd(self.competidor(), None).interpretar("<html></html>")


class FabricaTests(TestCase):
    def test_crea_el_adaptador_segun_el_tipo(self):
        fabrica = ScraperFactory(cliente_http=object())
        generico = Competidor(nombre="A", dominio="a.cl", tipo_extractor="generico", selector_precio=".p")
        json_ld = Competidor(nombre="B", dominio="b.cl", tipo_extractor="json_ld")
        self.assertIsInstance(fabrica.crear(generico), ExtractorGenerico)
        self.assertIsInstance(fabrica.crear(json_ld), ExtractorJsonLd)

    def test_tipo_desconocido(self):
        with self.assertRaises(ValueError):
            ScraperFactory(cliente_http=object()).crear(Competidor(tipo_extractor="ftp"))


@override_settings(SCRAPER_PERMITIR_RED_LOCAL=False)
class ClienteHTTPSeguridadTests(SimpleTestCase):
    def test_bloquea_red_interna_ssrf(self):
        for url in ["http://127.0.0.1:8000/", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data/"]:
            self.assertFalse(es_destino_permitido(url), url)
            with self.assertRaisesMessage(ErrorExtraccion, "red interna"):
                ClienteHTTP().obtener_html(url)

    def test_respeta_robots_txt(self):
        cliente = ClienteHTTP()
        robots = SimpleNamespace(status_code=200, text="User-agent: *\nDisallow: /privado/")
        with mock.patch("precios.servicios.extractores.es_destino_permitido", return_value=True), \
                mock.patch.object(cliente.sesion, "get", return_value=robots):
            with self.assertRaisesMessage(ErrorExtraccion, "robots.txt"):
                cliente.obtener_html("https://tienda.cl/privado/producto")

    def test_timeout_se_convierte_en_error_de_extraccion(self):
        import requests

        cliente = ClienteHTTP(respetar_robots=False)
        with mock.patch("precios.servicios.extractores.es_destino_permitido", return_value=True), \
                mock.patch.object(cliente.sesion, "get", side_effect=requests.Timeout):
            with self.assertRaisesMessage(ErrorExtraccion, "Tiempo de espera agotado"):
                cliente.obtener_html("https://tienda.cl/p")
