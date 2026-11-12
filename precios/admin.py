from django.contrib import admin

from .models import Alerta, Competidor, EjecucionExtraccion, PrecioCompetidor, Producto, ProductoCompetidor


class MapeoInline(admin.TabularInline):
    model = ProductoCompetidor
    extra = 0
    fields = ("competidor", "url", "estado", "activo")
    readonly_fields = ("estado",)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("sku", "nombre", "precio_propio", "umbral_alerta_pct", "activo")
    search_fields = ("sku", "nombre")
    inlines = [MapeoInline]


@admin.register(Competidor)
class CompetidorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "dominio", "tipo_extractor", "activo")


@admin.register(PrecioCompetidor)
class PrecioCompetidorAdmin(admin.ModelAdmin):
    list_display = ("mapeo", "precio_producto", "costo_envio", "brecha_pct", "estado", "fecha_captura")
    list_filter = ("estado", "mapeo__competidor")
    readonly_fields = [f.name for f in PrecioCompetidor._meta.fields]


@admin.register(Alerta)
class AlertaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "tipo", "mapeo", "brecha_pct", "enviada")
    list_filter = ("tipo", "enviada")


@admin.register(EjecucionExtraccion)
class EjecucionAdmin(admin.ModelAdmin):
    list_display = ("inicio", "origen", "usuario", "total", "exitosas", "fallidas", "alertas")
