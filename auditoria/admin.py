from django.contrib import admin

from .models import RegistroAuditoria


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "nombre_usuario", "accion", "objeto", "ip")
    list_filter = ("accion", "fecha")
    search_fields = ("nombre_usuario", "objeto", "detalle", "ip")
    readonly_fields = [f.name for f in RegistroAuditoria._meta.fields]

    # Solo lectura: nadie, ni siquiera un superusuario, edita la bitácora desde el admin.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
