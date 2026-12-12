"""Pruebas unitarias de ClienteHTTP, la pieza que concentra las protecciones de red
del scraper (SSRF, robots.txt, redirecciones, tiempo de espera y tamaño máximo).
La red se reemplaza por respuestas simuladas: ninguna prueba sale a internet."""
from unittest import mock

import requests
from django.test import SimpleTestCase, override_settings

from precios.servicios.extractores import TAMANO_MAXIMO_RESPUESTA, ClienteHTTP, ErrorExtraccion, convertir_monto
from precios.validadores import es_destino_permitido

PUBLICA = [(2, 1, 6, "", ("200.27.1.10", 0))]  # respuesta simulada de DNS: IP pública


def respuesta(codigo=200, cuerpo=b"<html>ok</html>", redireccion=False):
    r = mock.Mock(status_code=codigo, is_redirect=redireccion, encoding="utf-8", text=cuerpo.decode())
    r.raw.read.side_effect = lambda n, decode_content=True: cuerpo[:n]
    return r


@override_settings(SCRAPER_PERMITIR_RED_LOCAL=False)
@mock.patch("precios.validadores.socket.getaddrinfo", return_value=PUBLICA)
class ClienteHTTPTests(SimpleTestCase):
    def cliente(self, *respuestas, robots=False):
        c = ClienteHTTP(timeout=5, respetar_robots=robots)
        c.sesion = mock.Mock()
        c.sesion.get.side_effect = list(respuestas)
        return c

    def test_descarga_normal(self, _dns):
        c = self.cliente(respuesta())
        self.assertEqual(c.obtener_html("https://tienda.cl/p"), "<html>ok</html>")
        self.assertFalse(c.sesion.get.call_args.kwargs["allow_redirects"])  # nunca sigue redirecciones

    def test_rechaza_redirecciones(self, _dns):
        with self.assertRaisesMessage(ErrorExtraccion, "redirige"):
            self.cliente(respuesta(301, redireccion=True)).obtener_html("https://tienda.cl/p")

    def test_error_http(self, _dns):
        with self.assertRaisesMessage(ErrorExtraccion, "HTTP 500"):
            self.cliente(respuesta(500)).obtener_html("https://tienda.cl/p")

    def test_tiempo_de_espera(self, _dns):
        with self.assertRaisesMessage(ErrorExtraccion, "Tiempo de espera agotado (5 s)"):
            self.cliente(requests.Timeout()).obtener_html("https://tienda.cl/p")

    def test_error_de_conexion(self, _dns):
        with self.assertRaisesMessage(ErrorExtraccion, "ConnectionError"):
            self.cliente(requests.ConnectionError()).obtener_html("https://tienda.cl/p")

    def test_respuesta_demasiado_grande(self, _dns):
        enorme = b"x" * (TAMANO_MAXIMO_RESPUESTA + 10)
        with self.assertRaisesMessage(ErrorExtraccion, "demasiado grande"):
            self.cliente(respuesta(cuerpo=enorme)).obtener_html("https://tienda.cl/p")

    def test_robots_txt_que_prohibe(self, _dns):
        robots = respuesta(cuerpo=b"User-agent: *\nDisallow: /privado/")
        c = self.cliente(robots, robots=True)
        with self.assertRaisesMessage(ErrorExtraccion, "robots.txt"):
            c.obtener_html("https://tienda.cl/privado/p")

    def test_robots_txt_se_consulta_una_vez_por_sitio(self, _dns):
        robots = respuesta(cuerpo=b"User-agent: *\nDisallow: /privado/")
        c = self.cliente(robots, respuesta(), respuesta(), robots=True)
        c.obtener_html("https://tienda.cl/a")
        c.obtener_html("https://tienda.cl/b")
        self.assertEqual(c.sesion.get.call_count, 3)  # 1 robots.txt + 2 páginas

    def test_robots_txt_inaccesible_no_bloquea(self, _dns):
        c = self.cliente(requests.ConnectionError(), respuesta(), robots=True)
        self.assertEqual(c.obtener_html("https://tienda.cl/a"), "<html>ok</html>")


@override_settings(SCRAPER_PERMITIR_RED_LOCAL=False)
class ProteccionSSRFTests(SimpleTestCase):
    """OWASP A10:2021 (SSRF): el scraper no puede usarse para llegar a la red interna."""

    def resolver_a(self, ip):
        return mock.patch("precios.validadores.socket.getaddrinfo", return_value=[(2, 1, 6, "", (ip, 0))])

    def test_bloquea_direcciones_internas(self):
        for ip in ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1"]:
            with self.resolver_a(ip):
                self.assertFalse(es_destino_permitido("https://interno.example/"), ip)
                with self.assertRaisesMessage(ErrorExtraccion, "red interna"):
                    ClienteHTTP().obtener_html("https://interno.example/")

    def test_permite_direcciones_publicas(self):
        with self.resolver_a("200.27.1.10"):
            self.assertTrue(es_destino_permitido("https://tienda.cl/"))

    def test_dominio_que_no_existe(self):
        import socket

        with mock.patch("precios.validadores.socket.getaddrinfo", side_effect=socket.gaierror):
            self.assertFalse(es_destino_permitido("https://no-existe.invalid/"))

    def test_url_sin_servidor(self):
        self.assertFalse(es_destino_permitido("https:///sin-host"))


class ConvertirMontoTests(SimpleTestCase):
    def test_formatos_chilenos(self):
        casos = {"$1.299.990": 1299990, "$ 79.990,00": 79990, "Envío gratis": 0, "3990": 3990}
        for texto, esperado in casos.items():
            self.assertEqual(convertir_monto(texto), esperado, texto)

    def test_montos_invalidos(self):
        for texto in [None, "", "consultar", "$9.999.999.999"]:
            with self.assertRaises(ErrorExtraccion, msg=texto):
                convertir_monto(texto)
