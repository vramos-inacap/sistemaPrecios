from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("cuentas.urls")),
    path("", include("precios.urls")),
]

# La tienda simulada de competidores solo existe en desarrollo.
if settings.DEBUG:
    from tienda_demo.views import robots

    urlpatterns += [
        path("demo/", include("tienda_demo.urls")),
        path("robots.txt", robots),
    ]

handler403 = "cuentas.views.acceso_denegado"
