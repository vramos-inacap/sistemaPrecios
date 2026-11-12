"""Patrón Singleton: GestorConfiguracion centraliza los parámetros del sistema.

Existe una sola instancia en el proceso y una sola fila en la base de datos.
Se cachea para no consultar MySQL en cada uso y se refresca al guardar.
"""
import threading


class GestorConfiguracion:
    _instancia = None
    _candado = threading.Lock()

    def __new__(cls):
        if cls._instancia is None:
            with cls._candado:
                if cls._instancia is None:  # doble verificación (seguro en hilos)
                    cls._instancia = super().__new__(cls)
                    cls._instancia._config = None
        return cls._instancia

    def obtener(self):
        from precios.models import ConfiguracionSistema

        if self._config is None:
            self._config, _ = ConfiguracionSistema.objects.get_or_create(pk=1)
        return self._config

    def guardar(self, config):
        config.pk = 1
        config.full_clean()
        config.save()
        self._config = config
        return config

    def refrescar(self):
        self._config = None
        return self.obtener()
