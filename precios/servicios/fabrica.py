"""Patrón Factory Method: crea el adaptador correcto según el competidor.

Para soportar una tienda nueva con lógica especial basta con escribir una
subclase de IExtractorPrecios y registrarla aquí; nada más del sistema cambia
(principio Abierto/Cerrado de SOLID).
"""
from precios.models import Competidor

from .extractores import ClienteHTTP, ExtractorGenerico, ExtractorJsonLd


class ScraperFactory:
    _registro = {
        Competidor.TipoExtractor.GENERICO: ExtractorGenerico,
        Competidor.TipoExtractor.JSON_LD: ExtractorJsonLd,
    }

    def __init__(self, cliente_http=None):
        self.cliente_http = cliente_http or ClienteHTTP()

    @classmethod
    def registrar(cls, tipo, clase_extractor):
        cls._registro[tipo] = clase_extractor

    def crear(self, competidor):
        try:
            clase = self._registro[competidor.tipo_extractor]
        except KeyError:
            raise ValueError(f"No hay extractor registrado para '{competidor.tipo_extractor}'") from None
        return clase(competidor, self.cliente_http)
