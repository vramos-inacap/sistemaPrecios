from django import forms
from django.core.exceptions import ValidationError

from .models import Competidor, ConfiguracionSistema, Producto, ProductoCompetidor
from .validadores import validar_url_competidor


class FormularioBase(forms.ModelForm):
    """Agrega las clases de Bootstrap a cada campo del formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.CheckboxInput):
                clase = "form-check-input"
            elif isinstance(campo.widget, forms.Select):
                clase = "form-select"
            else:
                clase = "form-control"
            campo.widget.attrs["class"] = clase


class ProductoForm(FormularioBase):
    class Meta:
        model = Producto
        fields = ["sku", "nombre", "precio_propio", "umbral_alerta_pct", "activo"]

    def clean_sku(self):
        return self.cleaned_data["sku"].strip().upper()


class MapeoForm(FormularioBase):
    """RF-01: asociar una URL de competidor a un producto propio."""

    class Meta:
        model = ProductoCompetidor
        fields = ["competidor", "url", "activo"]
        widgets = {"url": forms.URLInput(attrs={"placeholder": "https://www.competidor.cl/producto/123"})}

    def __init__(self, *args, producto, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.producto = producto
        self.fields["competidor"].queryset = Competidor.objects.filter(activo=True)

    def clean(self):
        datos = super().clean()
        competidor = datos.get("competidor")
        if competidor:
            repetido = ProductoCompetidor.objects.filter(producto=self.instance.producto, competidor=competidor)
            if self.instance.pk:
                repetido = repetido.exclude(pk=self.instance.pk)
            if repetido.exists():
                self.add_error("competidor", "Este producto ya tiene una URL para ese competidor.")
                # Defecto D-04: al quitar el competidor de los datos limpios, Django ya no
                # valida el dominio de la URL en el modelo, y ese segundo error quedaba oculto.
                url = datos.get("url")
                if url:
                    try:
                        validar_url_competidor(url, competidor.dominio)
                    except ValidationError as exc:
                        self.add_error(None, exc)
        return datos


class CompetidorForm(FormularioBase):
    class Meta:
        model = Competidor
        fields = ["nombre", "dominio", "tipo_extractor", "selector_precio", "selector_envio", "activo"]


class ConfiguracionForm(FormularioBase):
    class Meta:
        model = ConfiguracionSistema
        fields = [
            "frecuencia_horas",
            "umbral_alerta_pct",
            "timeout_segundos",
            "pausa_entre_peticiones_seg",
            "errores_para_revision",
            "respetar_robots_txt",
            "correos_alerta",
        ]
        widgets = {"correos_alerta": forms.Textarea(attrs={"rows": 2})}
