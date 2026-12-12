"""Pruebas de seguridad (Paso 9.2): autenticación, autorización y escalación de
privilegios. Complementan el escaneo con OWASP ZAP verificando reglas de negocio
que un escáner automático no conoce (quién puede hacer qué)."""
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from auditoria.models import RegistroAuditoria
from precios.models import ConfiguracionSistema

from precios.tests.utilidades import CLAVE, configurar, crear_escenario, crear_usuarios

# Todas las rutas del sistema con el permiso que exigen (RBAC de cuentas/roles.py).
# (nombre de la ruta, argumentos, método, permiso requerido)
RUTAS = [
    ("dashboard", [], "get", "ver_dashboard"),
    ("producto_detalle", ["P"], "get", "ver_dashboard"),
    ("alertas", [], "get", "ver_dashboard"),
    ("exportar_excel", [], "get", "exportar_reportes"),
    ("exportar_pdf", [], "get", "exportar_reportes"),
    ("producto_nuevo", [], "get", "gestionar_productos"),
    ("producto_editar", ["P"], "get", "gestionar_productos"),
    ("mapeo_nuevo", ["P"], "get", "gestionar_productos"),
    ("mapeo_editar", ["P", "M"], "get", "gestionar_productos"),
    ("mapeo_eliminar", ["M"], "post", "gestionar_productos"),
    ("ejecutar_extraccion", [], "post", "ejecutar_extraccion"),
    ("competidores", [], "get", "gestionar_competidores"),
    ("competidor_nuevo", [], "get", "gestionar_competidores"),
    ("competidor_editar", ["C"], "get", "gestionar_competidores"),
    ("configuracion", [], "get", "configurar_sistema"),
    ("auditoria", [], "get", "ver_auditoria"),
]
PERMISOS_POR_ROL = {
    "lector": {"ver_dashboard", "exportar_reportes"},
    "analista": {"ver_dashboard", "exportar_reportes", "gestionar_productos", "ejecutar_extraccion"},
    "admin": {"ver_dashboard", "exportar_reportes", "gestionar_productos", "ejecutar_extraccion",
              "gestionar_competidores", "configurar_sistema", "ver_auditoria"},
}


class MatrizDeAutorizacionTests(TestCase):
    """Recorre las 16 rutas x 4 perfiles (anónimo, lector, analista, admin) = 64 casos."""

    def setUp(self):
        configurar()
        self.u = crear_usuarios()
        self.tv, mapeos = crear_escenario()
        self.mapeo = mapeos["Alfa"]

    def url(self, nombre, args):
        valores = {"P": self.tv.pk, "M": self.mapeo.pk, "C": self.mapeo.competidor_id}
        return reverse(nombre, args=[valores[a] for a in args])

    def test_anonimo_siempre_va_al_login(self):
        for nombre, args, metodo, _ in RUTAS:
            r = getattr(self.client, metodo)(self.url(nombre, args))
            self.assertEqual(r.status_code, 302, nombre)
            self.assertTrue(r["Location"].startswith(reverse("login")), nombre)

    def test_cada_rol_solo_accede_a_lo_que_le_corresponde(self):
        casos = 0
        for rol, permitidas in PERMISOS_POR_ROL.items():
            self.client.force_login(self.u[rol])
            for nombre, args, metodo, permiso in RUTAS:
                if nombre == "mapeo_eliminar":
                    continue  # se prueba aparte para no borrar el dato del resto de los casos
                r = getattr(self.client, metodo)(self.url(nombre, args))
                if permiso in permitidas:
                    self.assertIn(r.status_code, (200, 302), f"{rol} -> {nombre}")
                else:
                    self.assertEqual(r.status_code, 403, f"{rol} -> {nombre}")
                casos += 1
        self.assertEqual(casos, 45)

    def test_eliminar_url_solo_analista_o_admin(self):
        """Los 3 casos de la ruta que borra datos (completa la matriz de 64)."""
        from precios.models import ProductoCompetidor

        otra = ProductoCompetidor.objects.exclude(pk=self.mapeo.pk).first()
        self.client.force_login(self.u["lector"])
        self.assertEqual(self.client.post(self.url("mapeo_eliminar", ["M"])).status_code, 403)
        self.client.force_login(self.u["analista"])
        self.assertEqual(self.client.post(self.url("mapeo_eliminar", ["M"])).status_code, 302)
        self.client.force_login(self.u["admin"])
        self.assertEqual(self.client.post(reverse("mapeo_eliminar", args=[otra.pk])).status_code, 302)

    def test_url_de_otro_producto_responde_404(self):
        """No se puede editar una URL usando el identificador de otro producto."""
        from precios.models import Producto

        otro = Producto.objects.create(sku="OTRO", nombre="Otro", precio_propio=1000)
        self.client.force_login(self.u["analista"])
        r = self.client.get(reverse("mapeo_editar", args=[otro.pk, self.mapeo.pk]))
        self.assertEqual(r.status_code, 404)


class EscalacionDePrivilegiosTests(TestCase):
    def setUp(self):
        configurar()
        self.u = crear_usuarios()

    def test_lector_no_puede_cambiar_la_configuracion_por_post_directo(self):
        self.client.force_login(self.u["lector"])
        r = self.client.post(reverse("configuracion"), {"umbral_alerta_pct": "80", "frecuencia_horas": 6})
        self.assertEqual(r.status_code, 403)
        self.assertNotEqual(ConfiguracionSistema.objects.get().umbral_alerta_pct, 80)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=RegistroAuditoria.Accion.ACCESO_DENEGADO).exists())

    def test_analista_no_puede_crear_competidores(self):
        self.client.force_login(self.u["analista"])
        r = self.client.post(reverse("competidor_nuevo"), {"nombre": "X", "dominio": "x.cl", "tipo_extractor": "generico"})
        self.assertEqual(r.status_code, 403)

    def test_ningun_rol_de_negocio_entra_al_panel_de_django(self):
        for rol in ("lector", "analista", "admin"):
            self.client.force_login(self.u[rol])
            r = self.client.get("/admin/")
            self.assertEqual(r.status_code, 302, rol)  # no es staff: lo manda al login del panel
            self.assertIn("/admin/login/", r["Location"])

    def test_el_rol_se_lee_del_servidor_no_de_la_peticion(self):
        """Mandar parámetros como ?rol=Administrador no cambia nada."""
        self.client.force_login(self.u["lector"])
        r = self.client.get(reverse("configuracion") + "?rol=Administrador&is_staff=1")
        self.assertEqual(r.status_code, 403)


class AutenticacionTests(TestCase):
    def setUp(self):
        cache.clear()
        configurar()
        self.u = crear_usuarios()

    def login(self, usuario, clave, **extra):
        return self.client.post(reverse("login"), {"username": usuario, "password": clave}, **extra)

    def test_tras_5_fallos_ni_la_clave_correcta_entra(self):
        for _ in range(settings.LOGIN_MAX_INTENTOS):
            self.assertEqual(self.login("lector1", "incorrecta").status_code, 200)
        r = self.login("lector1", CLAVE)
        self.assertEqual(r.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(RegistroAuditoria.objects.filter(accion=RegistroAuditoria.Accion.LOGIN_BLOQUEADO).exists())

    def test_el_bloqueo_es_por_usuario_y_no_afecta_a_otros(self):
        for _ in range(settings.LOGIN_MAX_INTENTOS):
            self.login("lector1", "incorrecta")
        self.assertEqual(self.login("analista1", CLAVE).status_code, 302)

    def test_mensaje_generico_no_revela_si_el_usuario_existe(self):
        existe = self.login("lector1", "incorrecta").content.decode()
        no_existe = self.login("usuario_que_no_existe", "incorrecta").content.decode()
        self.assertEqual(existe.count("alert-danger"), no_existe.count("alert-danger"))
        self.assertNotIn("no existe", no_existe.lower())

    def test_login_no_redirige_a_sitios_externos(self):
        r = self.client.post(reverse("login") + "?next=https://sitio-malicioso.example/robar",
                             {"username": "lector1", "password": CLAVE})
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("sitio-malicioso", r["Location"])

    def test_cerrar_sesion_solo_por_post(self):
        self.client.force_login(self.u["lector"])
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_la_sesion_cambia_de_identificador_al_iniciar(self):
        """Previene fijación de sesión (session fixation)."""
        self.client.get(reverse("login"))
        self.client.session.save()
        antes = self.client.session.session_key
        self.login("lector1", CLAVE)
        self.assertNotEqual(antes, self.client.session.session_key)

    def test_politica_de_contrasenas(self):
        for debil in ["123456", "password", "inacap", "1234567890"]:
            with self.assertRaises(ValidationError, msg=debil):
                validate_password(debil)
        validate_password("Pricing-Seguro-2026")  # una frase larga sí es aceptada

    def test_configuracion_de_la_sesion(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 8 * 60 * 60)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
