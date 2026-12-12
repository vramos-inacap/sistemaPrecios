"""Pruebas de la página de inicio pública (templates/precios/inicio.html)."""
from django.test import TestCase
from django.urls import reverse

from .utilidades import configurar, crear_usuarios


class PaginaDeInicioTests(TestCase):
    def test_es_publica_y_muestra_los_servicios(self):
        r = self.client.get(reverse("inicio"))
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, "base_landing.html")
        for texto in ["Servicios", "Alertas por correo", "Reportes Excel y PDF", "Roles de acceso", "Iniciar sesión"]:
            self.assertContains(r, texto)
        self.assertContains(r, f'href="{reverse("login")}"')

    def test_no_muestra_el_menu_privado_ni_datos(self):
        r = self.client.get(reverse("inicio"))
        self.assertNotContains(r, reverse("auditoria"))
        self.assertNotContains(r, reverse("configuracion"))
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])  # mismas cabeceras de seguridad

    def test_con_sesion_lleva_directo_al_panel(self):
        configurar()
        self.client.force_login(crear_usuarios()["lector"])
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("dashboard"))

    def test_el_panel_sigue_protegido(self):
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])
