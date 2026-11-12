"""Tiendas competidoras SIMULADAS para la demostración (no se consulta ningún sitio real).

Cada tienda tiene un comportamiento distinto para mostrar los casos de la Etapa 1:
- "electro-sur": HTML con selectores CSS (extractor genérico).
- "mega-hogar": datos estructurados JSON-LD (otro adaptador).
- "tecno-ofertas": baja precios agresivamente en cada consulta -> dispara alertas.
- "tienda-caida": responde HTTP 500 -> demuestra la tolerancia a fallos (RNF-02).
"""
PRODUCTOS_DEMO = {
    "TV55-001": {"nombre": "Smart TV 55 pulgadas 4K", "precio_propio": 100000},
    "NB14-002": {"nombre": "Notebook 14\" Ryzen 5 16GB", "precio_propio": 549990},
    "REF-003": {"nombre": "Refrigerador No Frost 300 L", "precio_propio": 389990},
    "AUD-004": {"nombre": "Audífonos inalámbricos ANC", "precio_propio": 79990},
}

# precios por SKU: (precio, envío). Para "tecno-ofertas" es una secuencia de precios.
TIENDAS_DEMO = {
    "electro-sur": {
        "nombre": "ElectroSur",
        "extractor": "generico",
        "selector_precio": ".precio-oferta",
        "selector_envio": ".costo-envio",
        "precios": {"TV55-001": (95990, 4990), "NB14-002": (559990, 0), "REF-003": (399990, 9990), "AUD-004": (74990, 2990)},
    },
    "mega-hogar": {
        "nombre": "MegaHogar",
        "extractor": "json_ld",
        "precios": {"TV55-001": (104990, 0), "NB14-002": (539990, 5990), "REF-003": (379990, 0), "AUD-004": (82990, 0)},
    },
    "tecno-ofertas": {
        "nombre": "TecnoOfertas",
        "extractor": "generico",
        "selector_precio": "span[itemprop=price]",
        "selector_envio": "#envio",
        # Caso del criterio de aceptación 2: baja hasta $85.000 total (brecha 15 %)
        "secuencia": {
            "TV55-001": [(98990, 3990), (80000, 5000), (79990, 5000)],
            "NB14-002": [(549990, 0), (544990, 0), (469990, 0)],
            "REF-003": [(389990, 7990), (385990, 7990), (379990, 7990)],
            "AUD-004": [(79990, 0), (64990, 2990), (64990, 2990)],
        },
    },
    "tienda-caida": {
        "nombre": "TiendaCaída",
        "extractor": "generico",
        "selector_precio": ".precio",
        "selector_envio": ".envio",
        "falla": 500,
    },
}
