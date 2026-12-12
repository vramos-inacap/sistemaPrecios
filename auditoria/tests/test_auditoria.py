"""Pruebas de la app auditoria: registro inalterable (OWASP A09, trazabilidad exigida por
la Ley 21.459) y cabeceras de seguridad agregadas por el middleware."""
from django.test import TestCase
from django.urls import reverse

from auditoria.models import RegistroAuditoria


class AuditoriaInalterableTests(TestCase):
    def test_no_se_puede_modificar_ni_borrar(self):
        r = RegistroAuditoria.objects.create(accion="LOGIN_OK", nombre_usuario="x")
        r.detalle = "alterado"
        with self.assertRaises(PermissionError):
            r.save()
        with self.assertRaises(PermissionError):
            r.delete()


class CabecerasDeSeguridadTests(TestCase):
    def test_cabeceras_de_seguridad(self):
        r = self.client.get(reverse("login"))
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
