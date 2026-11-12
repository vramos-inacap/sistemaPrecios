"""Pruebas de seguridad: OWASP A01 (acceso), A02 (cripto/cabeceras), A03 (inyección)
y trazabilidad exigida por la Ley 21.459."""
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import RegistroAuditoria
from cuentas.roles import PERMISOS, puede
from precios.models import ProductoCompetidor
from precios.servicios.reportes import _sanitizar_celda
from precios.validadores import validar_selector_css, validar_url_competidor

from .utilidades import CLAVE, configurar, crear_escenario, crear_usuarios


class A01ControlDeAccesoTests(TestCase):
    def setUp(self):
        configurar()
        self.u = crear_usuarios()

    def test_sin_sesion_redirige_al_login(self):
        for nombre in ["dashboard", "alertas", "configuracion", "exportar_pdf"]:
            r = self.client.get(reverse(nombre))
            self.assertEqual(r.status_code, 302, nombre)
            self.assertIn(reverse("login"), r["Location"])

    def test_matriz_de_roles(self):
        esperado = {
            "admin": set(PERMISOS),
            "analista": {"ver_dashboard", "exportar_reportes", "gestionar_productos", "ejecutar_extraccion"},
            "lector": {"ver_dashboard", "exportar_reportes"},
        }
        for clave, permitidas in esperado.items():
            for accion in PERMISOS:
                self.assertEqual(puede(self.u[clave], accion), accion in permitidas, f"{clave}:{accion}")
        self.assertFalse(puede(self.u["admin"], "accion_inexistente"))  # denegar por defecto

    def test_lector_recibe_403_y_queda_registrado(self):
        self.client.force_login(self.u["lector"])
        for nombre in ["configuracion", "auditoria", "competidores", "producto_nuevo"]:
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403, nombre)
        self.assertEqual(self.client.post(reverse("ejecutar_extraccion")).status_code, 403)
        self.assertEqual(RegistroAuditoria.objects.filter(accion="ACCESO_DENEGADO").count(), 5)

    def test_analista_no_administra_el_sistema(self):
        self.client.force_login(self.u["analista"])
        self.assertEqual(self.client.get(reverse("producto_nuevo")).status_code, 200)
        self.assertEqual(self.client.get(reverse("configuracion")).status_code, 403)

    def test_acciones_que_modifican_solo_aceptan_post(self):
        self.client.force_login(self.u["admin"])
        self.assertEqual(self.client.get(reverse("ejecutar_extraccion")).status_code, 405)

    def test_post_sin_token_csrf_es_rechazado(self):
        from django.test import Client

        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.u["admin"])
        self.assertEqual(cliente.post(reverse("ejecutar_extraccion")).status_code, 403)


@override_settings(LOGIN_MAX_INTENTOS=3)
class FuerzaBrutaTests(TestCase):
    def setUp(self):
        cache.clear()
        crear_usuarios()

    def test_bloqueo_tras_intentos_fallidos(self):
        url = reverse("login")
        for _ in range(3):
            self.assertEqual(self.client.post(url, {"username": "admin1", "password": "mala"}).status_code, 200)
        # Incluso con la contraseña correcta queda bloqueado temporalmente
        r = self.client.post(url, {"username": "admin1", "password": CLAVE})
        self.assertEqual(r.status_code, 429)
        self.assertEqual(RegistroAuditoria.objects.filter(accion="LOGIN_FALLIDO").count(), 3)
        self.assertTrue(RegistroAuditoria.objects.filter(accion="LOGIN_BLOQUEADO").exists())

    def test_login_correcto_queda_auditado(self):
        r = self.client.post(reverse("login"), {"username": "admin1", "password": CLAVE})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(RegistroAuditoria.objects.filter(accion="LOGIN_OK", nombre_usuario="admin1").exists())


class A02CriptografiaYCabecerasTests(TestCase):
    def test_contrasenas_se_guardan_con_hash(self):
        u = crear_usuarios()["admin"]
        self.assertNotIn(CLAVE, u.password)
        self.assertTrue(u.check_password(CLAVE))

    def test_cabeceras_de_seguridad(self):
        r = self.client.get(reverse("login"))
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")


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


class AuditoriaInalterableTests(TestCase):
    def test_no_se_puede_modificar_ni_borrar(self):
        r = RegistroAuditoria.objects.create(accion="LOGIN_OK", nombre_usuario="x")
        r.detalle = "alterado"
        with self.assertRaises(PermissionError):
            r.save()
        with self.assertRaises(PermissionError):
            r.delete()
