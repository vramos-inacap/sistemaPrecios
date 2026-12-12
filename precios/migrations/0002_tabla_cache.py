"""Crea la tabla de la caché compartida (settings.CACHES) al ejecutar `migrate`,
para que nadie tenga que acordarse de correr `createcachetable` a mano."""
from django.core.management import call_command
from django.db import migrations


def crear_tabla_cache(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    dependencies = [("precios", "0001_initial")]
    operations = [migrations.RunPython(crear_tabla_cache, migrations.RunPython.noop)]
