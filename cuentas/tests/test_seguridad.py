"""Pruebas de seguridad de cuentas: OWASP A01 (control de acceso), A07 (fuerza bruta)
y A02 (contraseñas con hash)."""
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import RegistroAuditoria
from cuentas.roles import PERMISOS, puede
from precios.tests.utilidades import CLAVE, configurar, crear_usuarios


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
