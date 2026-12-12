"""Planificador de tareas (RF-03 frecuencia configurable).

Uso:
  python manage.py ejecutar_extraccion            # corre solo si ya corresponde (6/12/24 h)
  python manage.py ejecutar_extraccion --forzar   # corre ahora
  python manage.py ejecutar_extraccion --bucle    # proceso permanente (Docker / servidor)

En producción se agenda cada hora con cron, el Programador de tareas de Windows
o Cloud Scheduler; el propio comando decide si ya toca según la configuración.
"""
import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from precios.models import EjecucionExtraccion
from precios.servicios.extraccion import ServicioExtraccion


class Command(BaseCommand):
    help = "Ejecuta la extracción de precios de los competidores."

    def add_arguments(self, parser):
        parser.add_argument("--forzar", action="store_true", help="Ignora la frecuencia configurada.")
        parser.add_argument("--bucle", action="store_true", help="Queda corriendo y revisa cada --cada segundos.")
        parser.add_argument("--cada", type=int, default=300, help="Segundos entre revisiones en modo bucle.")

    def handle(self, *args, **opciones):
        if opciones["bucle"]:
            self.stdout.write(self.style.NOTICE("Planificador iniciado (Ctrl+C para detener)."))
            while True:
                self._una_vez(forzar=False)
                time.sleep(opciones["cada"])
        else:
            self._una_vez(forzar=opciones["forzar"])

    def _una_vez(self, forzar):
        if ServicioExtraccion.hay_ejecucion_en_curso():
            self.stdout.write("Hay otra extracción en curso; se omite esta revisión.")
            return
        servicio = ServicioExtraccion()
        if not forzar and not servicio.corresponde_ejecutar():
            self.stdout.write(
                f"Aún no corresponde (frecuencia {servicio.config.frecuencia_horas} h, "
                f"última: {timezone.localtime(servicio.config.ultima_ejecucion):%d-%m-%Y %H:%M})."
            )
            return
        ejecucion = servicio.ejecutar(origen=EjecucionExtraccion.Origen.PROGRAMADA)
        self.stdout.write(
            self.style.SUCCESS(
                f"Ejecución #{ejecucion.pk}: {ejecucion.exitosas} exitosas, "
                f"{ejecucion.fallidas} con error, {ejecucion.alertas} alertas de precio."
            )
        )
