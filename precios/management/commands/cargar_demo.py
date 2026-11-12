"""Carga datos de demostración: usuarios por rol, competidores (tienda simulada),
productos y mapeos. Solo para desarrollo / presentación.

  python manage.py cargar_demo --password "UnaClaveSegura2026"
"""
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError

from cuentas.roles import ADMINISTRADOR, ANALISTA, LECTOR
from precios.models import Competidor, Producto, ProductoCompetidor
from precios.servicios.configuracion import GestorConfiguracion
from tienda_demo.catalogo import PRODUCTOS_DEMO, TIENDAS_DEMO


class Command(BaseCommand):
    help = "Crea datos de demostración (usuarios, competidores, productos)."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Contraseña para los 3 usuarios demo.")
        parser.add_argument("--host", default="127.0.0.1:8000", help="Host donde corre runserver.")

    def handle(self, *args, **op):
        if len(op["password"]) < 10:
            raise CommandError("La contraseña debe tener al menos 10 caracteres.")
        for nombre, rol in [("admin", ADMINISTRADOR), ("analista", ANALISTA), ("lector", LECTOR)]:
            usuario, creado = User.objects.get_or_create(username=nombre, defaults={"email": f"{nombre}@demo.local"})
            usuario.set_password(op["password"])
            usuario.is_staff = rol == ADMINISTRADOR
            usuario.save()
            usuario.groups.set([Group.objects.get_or_create(name=rol)[0]])
            self.stdout.write(f"  usuario {nombre:9} -> {rol}")

        host = op["host"]
        dominio = host.split(":")[0]
        competidores = {}
        for slug, tienda in TIENDAS_DEMO.items():
            competidores[slug], _ = Competidor.objects.update_or_create(
                nombre=tienda["nombre"],
                defaults={
                    "dominio": dominio,
                    "tipo_extractor": tienda["extractor"],
                    "selector_precio": tienda.get("selector_precio", ""),
                    "selector_envio": tienda.get("selector_envio", ""),
                },
            )
        for sku, p in PRODUCTOS_DEMO.items():
            producto, _ = Producto.objects.update_or_create(
                sku=sku, defaults={"nombre": p["nombre"], "precio_propio": p["precio_propio"]}
            )
            for slug in TIENDAS_DEMO:
                ProductoCompetidor.objects.update_or_create(
                    producto=producto,
                    competidor=competidores[slug],
                    defaults={"url": f"http://{host}/demo/{slug}/producto/{sku}/"},
                )

        gestor = GestorConfiguracion()
        config = gestor.obtener()
        config.correos_alerta = "gerente.pricing@demo.local"
        config.umbral_alerta_pct = Decimal("10.00")
        config.pausa_entre_peticiones_seg = Decimal("0.2")
        config.errores_para_revision = 2
        gestor.guardar(config)
        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados."))
