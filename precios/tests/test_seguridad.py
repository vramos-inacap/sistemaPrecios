"""Pruebas de seguridad de precios: OWASP A03 (inyección), listas blancas de URL y
selectores, y sanitización de celdas al exportar a Excel."""
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from precios.models import ProductoCompetidor
from precios.servicios.reportes import _sanitizar_celda
from precios.validadores import validar_selector_css, validar_url_competidor

from .utilidades import configurar, crear_escenario, crear_usuarios


class A03InyeccionTests(TestCase):
    def test_url_de_competidor_lista_blanca(self):
        validar_url_competidor("https://www.alfa.cl/tv", "alfa.cl")  # válida
        for url in [
            "javascript:alert(1)",
            "file:///etc/passwd",
            "https://alfa.cl.atacante.com/tv",
            "https://usuario:clave@alfa.cl/tv",
            "https://otro.cl/tv",
        ]:
            with self.assertRaises(ValidationError, msg=url):
                validar_url_competidor(url, "alfa.cl")

    def test_selector_css_lista_blanca(self):
        validar_selector_css("span[itemprop=price]")
        with self.assertRaises(ValidationError):
            validar_selector_css("<script>alert(1)</script>")

    def test_formulario_rechaza_url_de_otro_dominio(self):
        configurar()
        self.client.force_login(crear_usuarios()["analista"])
        tv, mapeos = crear_escenario()
        alfa = mapeos["Alfa"].competidor
        mapeos["Alfa"].delete()
        r = self.client.post(
            reverse("mapeo_nuevo", args=[tv.pk]), {"competidor": alfa.pk, "url": "https://malicioso.com/x", "activo": "on"}
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "debe pertenecer al dominio")
        self.assertFalse(ProductoCompetidor.objects.filter(competidor=alfa).exists())

    def test_busqueda_con_sql_malicioso_no_afecta(self):
        self.client.force_login(crear_usuarios()["admin"])
        r = self.client.get(reverse("auditoria"), {"accion": "' OR 1=1; DROP TABLE auth_user; --"})
        self.assertEqual(r.status_code, 200)
        from django.contrib.auth.models import User

        self.assertTrue(User.objects.exists())

    def test_xss_se_escapa_en_plantillas(self):
        configurar()
        tv, _ = crear_escenario()
        tv.nombre = "<script>alert('xss')</script>"
        tv.save()
        self.client.force_login(crear_usuarios()["lector"])
        r = self.client.get(reverse("dashboard"))
        self.assertNotContains(r, "<script>alert")
        self.assertContains(r, "&lt;script&gt;")

    def test_inyeccion_de_formulas_en_excel(self):
        self.assertEqual(_sanitizar_celda("=HYPERLINK(\"http://x\")"), "'=HYPERLINK(\"http://x\")")
        self.assertEqual(_sanitizar_celda("Smart TV"), "Smart TV")
        self.assertEqual(_sanitizar_celda(100), 100)
