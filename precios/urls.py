from django.urls import path

from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),  # página de inicio pública (sin sesión)
    path("panel/", views.dashboard, name="dashboard"),
    path("productos/nuevo/", views.producto_form, name="producto_nuevo"),
    path("productos/<int:pk>/", views.producto_detalle, name="producto_detalle"),
    path("productos/<int:pk>/editar/", views.producto_form, name="producto_editar"),
    path("productos/<int:producto_pk>/urls/nueva/", views.mapeo_form, name="mapeo_nuevo"),
    path("productos/<int:producto_pk>/urls/<int:pk>/", views.mapeo_form, name="mapeo_editar"),
    path("urls/<int:pk>/eliminar/", views.mapeo_eliminar, name="mapeo_eliminar"),
    path("competidores/", views.competidores, name="competidores"),
    path("competidores/nuevo/", views.competidor_form, name="competidor_nuevo"),
    path("competidores/<int:pk>/", views.competidor_form, name="competidor_editar"),
    path("extraccion/ejecutar/", views.ejecutar_extraccion, name="ejecutar_extraccion"),
    path("alertas/", views.alertas, name="alertas"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("auditoria/", views.auditoria, name="auditoria"),
    path("reportes/excel/", views.exportar_excel, name="exportar_excel"),
    path("reportes/pdf/", views.exportar_pdf, name="exportar_pdf"),
]
