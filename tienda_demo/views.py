import json

from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.http import Http404, HttpResponse, HttpResponseServerError
from django.shortcuts import render

from .catalogo import PRODUCTOS_DEMO, TIENDAS_DEMO


def _precio(slug, tienda, sku):
    if "secuencia" in tienda:
        clave = f"demo:{slug}:{sku}:visitas"
        visitas = cache.get(clave, 0)
        cache.set(clave, visitas + 1, None)
        secuencia = tienda["secuencia"][sku]
        return secuencia[min(visitas, len(secuencia) - 1)]
    return tienda["precios"][sku]


@login_not_required
def producto(request, slug, sku):
    tienda = TIENDAS_DEMO.get(slug)
    if tienda is None or sku not in PRODUCTOS_DEMO:
        raise Http404
    if tienda.get("falla"):
        return HttpResponseServerError("Error interno del servidor (simulado)")
    precio, envio = _precio(slug, tienda, sku)
    contexto = {"tienda": tienda, "slug": slug, "sku": sku, "nombre": PRODUCTOS_DEMO[sku]["nombre"], "precio": precio, "envio": envio}
    if tienda["extractor"] == "json_ld":
        contexto["json_ld"] = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "Product",
                "name": contexto["nombre"],
                "sku": sku,
                "offers": {
                    "@type": "Offer",
                    "price": precio,
                    "priceCurrency": "CLP",
                    "shippingDetails": {"shippingRate": {"value": envio, "currency": "CLP"}},
                },
            }
        ).replace("<", "\\u003c")  # evita cerrar el <script> con datos
    return render(request, f"tienda_demo/{slug if slug != 'tienda-caida' else 'electro-sur'}.html", contexto)


@login_not_required
def robots(request):
    return HttpResponse("User-agent: *\nDisallow: /demo/privado/\n", content_type="text/plain")
