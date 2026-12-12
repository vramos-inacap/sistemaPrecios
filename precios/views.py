"""Controladores (la "C" de MVC). Cada vista declara explícitamente qué acción del
RBAC necesita; las que modifican datos solo aceptan POST con token CSRF."""
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar
from cuentas.decoradores import requiere_permiso

from .forms import CompetidorForm, ConfiguracionForm, MapeoForm, ProductoForm
from .models import Alerta, Competidor, EjecucionExtraccion, PrecioCompetidor, Producto, ProductoCompetidor
from .servicios import reportes
from .servicios.comparacion import ServicioComparacionPrecios
from .servicios.configuracion import GestorConfiguracion
from .servicios.extraccion import ServicioExtraccion, ejecutar_en_segundo_plano


# --- Página de inicio (pública) -------------------------------------------------
@login_not_required
def inicio(request):
    """Presenta el sistema y sus servicios a quien aún no inicia sesión.
    Quien ya inició sesión va directo a su panel."""
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "precios/inicio.html")


# --- Dashboard ----------------------------------------------------------------
@requiere_permiso("ver_dashboard")
def dashboard(request):
    datos = ServicioComparacionPrecios().datos_dashboard()
    contexto = {
        "datos": datos,
        "alertas": Alerta.objects.select_related("mapeo__producto", "mapeo__competidor")[:6],
        "ultima_ejecucion": EjecucionExtraccion.objects.first(),
        "config": GestorConfiguracion().obtener(),
    }
    return render(request, "precios/dashboard.html", contexto)


@requiere_permiso("ver_dashboard")
def producto_detalle(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    mapeos = producto.mapeos.select_related("competidor")
    historial = (
        PrecioCompetidor.objects.filter(mapeo__producto=producto)
        .select_related("mapeo__competidor")
        .order_by("-fecha_captura")[:40]
    )
    return render(
        request,
        "precios/producto_detalle.html",
        {"producto": producto, "mapeos": mapeos, "historial": historial,
         "umbral": ServicioComparacionPrecios.umbral_para(producto)},
    )


# --- Productos (RF-01) ----------------------------------------------------------
@requiere_permiso("gestionar_productos")
@require_http_methods(["GET", "POST"])
def producto_form(request, pk=None):
    producto = get_object_or_404(Producto, pk=pk) if pk else None
    form = ProductoForm(request.POST or None, instance=producto)
    if request.method == "POST" and form.is_valid():
        producto = form.save()
        accion = RegistroAuditoria.Accion.MODIFICAR if pk else RegistroAuditoria.Accion.CREAR
        registrar(accion, request=request, objeto=f"Producto {producto}", detalle=str(form.changed_data))
        ServicioComparacionPrecios.invalidar_cache()
        messages.success(request, "Producto guardado.")
        return redirect("producto_detalle", pk=producto.pk)
    return render(request, "precios/formulario.html", {"form": form, "titulo": "Editar producto" if pk else "Nuevo producto"})


@requiere_permiso("gestionar_productos")
@require_http_methods(["GET", "POST"])
def mapeo_form(request, producto_pk, pk=None):
    producto = get_object_or_404(Producto, pk=producto_pk)
    mapeo = get_object_or_404(ProductoCompetidor, pk=pk, producto=producto) if pk else None
    form = MapeoForm(request.POST or None, instance=mapeo, producto=producto)
    if request.method == "POST" and form.is_valid():
        mapeo = form.save(commit=False)
        if "url" in form.changed_data:  # URL nueva: se vuelve a validar desde cero
            mapeo.estado = ProductoCompetidor.Estado.PENDIENTE
            mapeo.errores_consecutivos = 0
        mapeo.save()
        accion = RegistroAuditoria.Accion.MODIFICAR if pk else RegistroAuditoria.Accion.CREAR
        registrar(accion, request=request, objeto=f"Mapeo {mapeo}", detalle=mapeo.url)
        ServicioComparacionPrecios.invalidar_cache()
        messages.success(request, "URL de competidor guardada.")
        return redirect("producto_detalle", pk=producto.pk)
    titulo = f"URL de competidor para {producto.nombre}"
    return render(request, "precios/formulario.html", {"form": form, "titulo": titulo})


@requiere_permiso("gestionar_productos")
@require_POST
def mapeo_eliminar(request, pk):
    mapeo = get_object_or_404(ProductoCompetidor, pk=pk)
    producto_pk = mapeo.producto_id
    registrar(RegistroAuditoria.Accion.ELIMINAR, request=request, objeto=f"Mapeo {mapeo}", detalle=mapeo.url)
    mapeo.delete()
    ServicioComparacionPrecios.invalidar_cache()
    messages.success(request, "URL eliminada.")
    return redirect("producto_detalle", pk=producto_pk)


# --- Competidores ----------------------------------------------------------------
@requiere_permiso("gestionar_competidores")
def competidores(request):
    return render(request, "precios/competidores.html", {"competidores": Competidor.objects.all()})


@requiere_permiso("gestionar_competidores")
@require_http_methods(["GET", "POST"])
def competidor_form(request, pk=None):
    competidor = get_object_or_404(Competidor, pk=pk) if pk else None
    form = CompetidorForm(request.POST or None, instance=competidor)
    if request.method == "POST" and form.is_valid():
        competidor = form.save()
        accion = RegistroAuditoria.Accion.MODIFICAR if pk else RegistroAuditoria.Accion.CREAR
        registrar(accion, request=request, objeto=f"Competidor {competidor}", detalle=str(form.changed_data))
        messages.success(request, "Competidor guardado.")
        return redirect("competidores")
    return render(request, "precios/formulario.html", {"form": form, "titulo": "Competidor"})


# --- Extracción manual -----------------------------------------------------------
@requiere_permiso("ejecutar_extraccion")
@require_POST
def ejecutar_extraccion(request):
    if ServicioExtraccion.hay_ejecucion_en_curso():
        messages.warning(request, "Ya hay una extracción en curso. Espera a que termine para iniciar otra.")
        return redirect("dashboard")
    ejecucion = EjecucionExtraccion.objects.create(origen=EjecucionExtraccion.Origen.MANUAL, usuario=request.user)
    ejecutar_en_segundo_plano(
        lambda: ServicioExtraccion().ejecutar(
            origen=EjecucionExtraccion.Origen.MANUAL, usuario=request.user, request=request, ejecucion=ejecucion
        )
    )
    messages.info(
        request,
        f"Extracción #{ejecucion.pk} iniciada. Los precios se actualizarán en el dashboard al terminar "
        "(puedes seguir usando el sistema mientras tanto).",
    )
    return redirect("dashboard")


# --- Alertas, configuración y auditoría ------------------------------------------
@requiere_permiso("ver_dashboard")
def alertas(request):
    pagina = Paginator(Alerta.objects.select_related("mapeo__producto", "mapeo__competidor"), 25).get_page(
        request.GET.get("page")
    )
    return render(request, "precios/alertas.html", {"pagina": pagina})


@requiere_permiso("configurar_sistema")
@require_http_methods(["GET", "POST"])
def configuracion(request):
    gestor = GestorConfiguracion()
    form = ConfiguracionForm(request.POST or None, instance=gestor.refrescar())
    if request.method == "POST" and form.is_valid():
        gestor.guardar(form.save(commit=False))
        registrar(
            RegistroAuditoria.Accion.CONFIGURACION,
            request=request,
            objeto="ConfiguracionSistema",
            detalle=", ".join(f"{c}={form.cleaned_data[c]}" for c in form.changed_data),
        )
        ServicioComparacionPrecios.invalidar_cache()
        messages.success(request, "Configuración actualizada.")
        return redirect("configuracion")
    return render(request, "precios/formulario.html", {"form": form, "titulo": "Configuración del sistema"})


@requiere_permiso("ver_auditoria")
def auditoria(request):
    registros = RegistroAuditoria.objects.all()
    accion = request.GET.get("accion")
    if accion in RegistroAuditoria.Accion.values:  # lista blanca del filtro
        registros = registros.filter(accion=accion)
    pagina = Paginator(registros, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "precios/auditoria.html",
        {"pagina": pagina, "acciones": RegistroAuditoria.Accion.choices, "accion": accion},
    )


# --- Exportación (RF-05) ---------------------------------------------------------
def _descarga(contenido, tipo, extension):
    nombre = f"reporte_precios_{timezone.localtime():%Y%m%d_%H%M}.{extension}"
    respuesta = HttpResponse(contenido, content_type=tipo)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@requiere_permiso("exportar_reportes")
def exportar_excel(request):
    datos = ServicioComparacionPrecios().datos_dashboard()
    registrar(RegistroAuditoria.Accion.EXPORTAR, request=request, objeto="Excel")
    return _descarga(
        reportes.generar_excel(datos), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    )


@requiere_permiso("exportar_reportes")
def exportar_pdf(request):
    datos = ServicioComparacionPrecios().datos_dashboard()
    registrar(RegistroAuditoria.Accion.EXPORTAR, request=request, objeto="PDF")
    return _descarga(reportes.generar_pdf(datos, request.user.get_username()), "application/pdf", "pdf")
