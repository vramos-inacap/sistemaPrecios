"""Modelo de datos del Sistema Inteligente de Precios (diagrama de clases, Etapa 1).

Montos en pesos chilenos enteros (CLP no usa decimales) -> sin errores de redondeo.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .validadores import validar_selector_css, validar_url_competidor


class Competidor(models.Model):
    class TipoExtractor(models.TextChoices):
        GENERICO = "generico", "Genérico (selectores CSS)"
        JSON_LD = "json_ld", "Datos estructurados JSON-LD (schema.org)"

    nombre = models.CharField(max_length=100, unique=True)
    dominio = models.CharField(
        max_length=253,
        help_text="Dominio autorizado, ej. tienda.cl. Las URLs mapeadas deben pertenecer a él.",
    )
    tipo_extractor = models.CharField("forma de lectura", max_length=20, choices=TipoExtractor.choices, default=TipoExtractor.GENERICO)
    selector_precio = models.CharField(
        max_length=200, blank=True, validators=[validar_selector_css], help_text="Selector CSS del precio, ej. .precio"
    )
    selector_envio = models.CharField(
        max_length=200, blank=True, validators=[validar_selector_css], help_text="Selector CSS del costo de envío"
    )
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "competidores"

    def __str__(self):
        return self.nombre

    def clean(self):
        self.dominio = (self.dominio or "").strip().lower()
        if self.tipo_extractor == self.TipoExtractor.GENERICO and not self.selector_precio:
            raise ValidationError({"selector_precio": "El extractor genérico necesita un selector de precio."})


class Producto(models.Model):
    """Producto Base: artículo del catálogo propio."""

    sku = models.CharField("SKU", max_length=40, unique=True)
    nombre = models.CharField(max_length=150)
    precio_propio = models.PositiveIntegerField(validators=[MinValueValidator(1)], help_text="Precio propio en CLP")
    umbral_alerta_pct = models.DecimalField(
        "umbral de alerta (%)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.5")), MaxValueValidator(Decimal("90"))],
        help_text="Vacío = usar el umbral general del sistema.",
    )
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)
    modificado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.sku} - {self.nombre}"


class ProductoCompetidor(models.Model):
    """RF-01: mapeo manual 1 a N entre un producto propio y las URLs de los competidores."""

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        OK = "OK", "Operativa"
        REQUIERE_REVISION = "REVISION", "Requiere revisión"

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="mapeos")
    competidor = models.ForeignKey(Competidor, on_delete=models.PROTECT, related_name="mapeos")
    url = models.URLField("URL", max_length=500)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    errores_consecutivos = models.PositiveSmallIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "URL de competidor"
        verbose_name_plural = "URLs de competidores"
        constraints = [models.UniqueConstraint(fields=["producto", "competidor"], name="un_mapeo_por_competidor")]

    def __str__(self):
        return f"{self.producto.sku} @ {self.competidor}"

    def clean(self):
        if self.competidor_id and self.url:
            validar_url_competidor(self.url, self.competidor.dominio)

    @property
    def ultima_captura(self):
        return self.capturas.order_by("-fecha_captura").first()


def calcular_brecha_pct(precio_propio, precio_total_competidor):
    """Brecha Porcentual = (precio propio - precio total competidor) / precio propio x 100.

    Positiva: el competidor es MÁS BARATO que nosotros (riesgo de perder ventas).
    Negativa: el competidor es más caro.
    Ej. (Etapa 1): propio $100.000, competidor total $85.000 -> brecha 15,00 %.
    """
    if not precio_propio:
        return None
    brecha = (Decimal(precio_propio) - Decimal(precio_total_competidor)) * 100 / Decimal(precio_propio)
    return brecha.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class PrecioCompetidor(models.Model):
    """Captura de precio: desglosa precioProducto y costoEnvio (feedback del Analista)."""

    class Estado(models.TextChoices):
        EXITOSA = "EXITOSA", "Exitosa"
        ERROR = "ERROR", "Error de captura"

    mapeo = models.ForeignKey(ProductoCompetidor, on_delete=models.CASCADE, related_name="capturas")
    precio_producto = models.PositiveIntegerField(null=True, blank=True)
    costo_envio = models.PositiveIntegerField(null=True, blank=True)
    precio_propio_referencia = models.PositiveIntegerField(
        help_text="Precio propio vigente al momento de la captura (historial consistente)."
    )
    brecha_pct = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices)
    mensaje_error = models.CharField(max_length=300, blank=True)
    fecha_captura = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fecha_captura"]
        verbose_name = "precio de competidor"
        verbose_name_plural = "precios de competidores"
        constraints = [
            # Integridad: una captura exitosa SIEMPRE trae precio y envío.
            models.CheckConstraint(
                condition=models.Q(estado="ERROR")
                | (models.Q(precio_producto__isnull=False) & models.Q(costo_envio__isnull=False)),
                name="captura_exitosa_completa",
            )
        ]

    def __str__(self):
        return f"{self.mapeo} {self.estado} {self.fecha_captura:%Y-%m-%d %H:%M}"

    @property
    def precio_total(self):
        if self.precio_producto is None:
            return None
        return self.precio_producto + (self.costo_envio or 0)


class Alerta(models.Model):
    class Tipo(models.TextChoices):
        BRECHA = "BRECHA", "Competidor más barato que el umbral"
        URL_ROTA = "URL_ROTA", "URL requiere revisión"

    mapeo = models.ForeignKey(ProductoCompetidor, on_delete=models.CASCADE, related_name="alertas")
    captura = models.ForeignKey(PrecioCompetidor, null=True, blank=True, on_delete=models.SET_NULL)
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    brecha_pct = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    umbral_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    mensaje = models.CharField(max_length=300)
    destinatarios = models.TextField(blank=True)
    enviada = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.mapeo}"


class ConfiguracionSistema(models.Model):
    """Parámetros globales. Una única fila (pk=1), administrada por GestorConfiguracion."""

    FRECUENCIAS = [(6, "Cada 6 horas"), (12, "Cada 12 horas"), (24, "Cada 24 horas")]

    frecuencia_horas = models.PositiveSmallIntegerField("frecuencia de extracción", choices=FRECUENCIAS, default=12)
    umbral_alerta_pct = models.DecimalField(
        "umbral general de alerta (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("10.00"),
        validators=[MinValueValidator(Decimal("0.5")), MaxValueValidator(Decimal("90"))],
    )
    timeout_segundos = models.PositiveSmallIntegerField(
        "tiempo máximo de espera por página (s)",
        default=10, validators=[MinValueValidator(2), MaxValueValidator(60)]
    )
    pausa_entre_peticiones_seg = models.DecimalField(
        "pausa entre peticiones (s)",
        max_digits=4,
        decimal_places=1,
        default=Decimal("2.0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("30"))],
        help_text="Cortesía con los sitios competidores: evita saturarlos y que bloqueen al bot.",
    )
    respetar_robots_txt = models.BooleanField("respetar robots.txt de las tiendas", default=True)
    errores_para_revision = models.PositiveSmallIntegerField(
        "errores consecutivos para marcar 'Requiere revisión'", default=3, validators=[MinValueValidator(1)]
    )
    correos_alerta = models.TextField(
        "correos que reciben las alertas",
        blank=True, help_text="Correos separados por coma que reciben las alertas (ej. gerente de pricing)."
    )
    ultima_ejecucion = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "configuración del sistema"
        verbose_name_plural = "configuración del sistema"

    def __str__(self):
        return "Configuración del sistema"

    def lista_correos(self):
        return [c.strip() for c in self.correos_alerta.split(",") if c.strip()]

    def clean(self):
        from django.core.validators import validate_email

        for correo in self.lista_correos():
            try:
                validate_email(correo)
            except ValidationError:
                raise ValidationError({"correos_alerta": f"Correo inválido: {correo}"}) from None


class EjecucionExtraccion(models.Model):
    class Origen(models.TextChoices):
        PROGRAMADA = "PROGRAMADA", "Programada"
        MANUAL = "MANUAL", "Manual"

    origen = models.CharField(max_length=10, choices=Origen.choices)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    inicio = models.DateTimeField(auto_now_add=True)
    fin = models.DateTimeField(null=True, blank=True)
    total = models.PositiveIntegerField(default=0)
    exitosas = models.PositiveIntegerField(default=0)
    fallidas = models.PositiveIntegerField(default=0)
    alertas = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-inicio"]
        verbose_name = "ejecución de extracción"
        verbose_name_plural = "ejecuciones de extracción"
