"""Pruebas del panel privado (diseño estilo SB Admin 2).

Verifican que el menú lateral muestra solo lo que cada rol puede ver
y que el contador de alertas nuevas funciona.
"""
from django.test import TestCase
from django.urls import reverse

from precios.models import Alerta
from .utilidades import configurar, crear_escenario, crear_usuarios


class MenuLateralPorRolTest(TestCase):
    def setUp(self):
        configurar()
        self.u = crear_usuarios()

    def menu(self, rol):
        self.client.force_login(self.u[rol])
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 200)
        return r

    def test_lector_solo_ve_dashboard_y_alertas(self):
        r = self.menu("lector")
        self.assertContains(r, f'href="{reverse("alertas")}"')
        for ruta in ("competidores", "configuracion", "auditoria"):
            self.assertNotContains(r, f'href="{reverse(ruta)}"')

    def test_analista_no_ve_administracion(self):
        r = self.menu("analista")
        self.assertNotContains(r, "Administración")
        self.assertNotContains(r, f'href="{reverse("auditoria")}"')

    def test_administrador_ve_todo_el_menu(self):
        r = self.menu("admin")
        for ruta in ("alertas", "competidores", "configuracion", "auditoria"):
            self.assertContains(r, f'href="{reverse(ruta)}"')

    def test_pie_y_rol_en_barra_superior(self):
        r = self.menu("lector")
        self.assertContains(r, "Proyecto académico · INACAP · 2026")
        self.assertContains(r, "Lector")


class ContadorAlertasTest(TestCase):
    def test_muestra_alertas_de_las_ultimas_24_horas(self):
        configurar()
        u = crear_usuarios()
        _, mapeos = crear_escenario()
        mapeo = next(iter(mapeos.values()))
        Alerta.objects.create(mapeo=mapeo, tipo=Alerta.Tipo.BRECHA, mensaje="prueba")
        self.client.force_login(u["lector"])
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, 'class="contador"')
