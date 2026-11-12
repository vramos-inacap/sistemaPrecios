# Sistema Inteligente de Precios — Prototipo funcional

Prototipo de la Etapa 2 (Paso 7) del proyecto de Ingeniería de Software.
Monitorea los precios de la competencia, calcula la brecha frente al precio propio
(incluyendo el costo de envío) y avisa por correo cuando un competidor queda más barato que el umbral.

**Tecnologías:** Python · Django 6.0 · MySQL · HTML + Bootstrap 5 · CSS · JavaScript
**Equipo:** Vicente Ramos, John Gonzales, Kevin Muñoz, Fernando Rojas

## Estructura (proyecto creado con `django-admin startproject sistemaPrecios`)

```
sistemaPrecios/
├── manage.py
├── sistemaPrecios/          # proyecto: settings.py, urls.py, wsgi.py, asgi.py
├── precios/                 # app principal: productos, competidores, capturas, alertas, dashboard
│   ├── models.py  views.py  urls.py  forms.py  admin.py
│   ├── validadores.py       # validación de URLs y selectores (seguridad)
│   ├── servicios/           # lógica de negocio separada de las vistas
│   │   ├── extractores.py   #   lee el precio y el envío desde la página del competidor (patrón Adapter)
│   │   ├── fabrica.py       #   elige qué extractor usar según el competidor (patrón Factory)
│   │   ├── comparacion.py   #   calcula la brecha y decide si hay alerta (patrón Observer)
│   │   ├── notificadores.py #   envía el correo y deja el registro (observadores)
│   │   ├── configuracion.py #   parámetros del sistema en un solo lugar (patrón Singleton)
│   │   ├── extraccion.py    #   recorre todas las URLs sin detenerse si una falla
│   │   └── reportes.py      #   genera Excel y PDF
│   ├── templatetags/        # filtros para mostrar $1.299.990 y +15,00 %
│   └── management/commands/ # comandos propios: ejecutar_extraccion y cargar_demo
├── cuentas/                 # login con bloqueo y roles (Administrador, Analista, Lector)
├── auditoria/               # bitácora de acciones (Ley 21.459)
├── tienda_demo/             # tiendas competidoras SIMULADAS para la demostración
├── templates/               # HTML con Bootstrap
├── static/css/estilos.css   # estilos propios
├── static/js/app.js         # JavaScript (confirmaciones, buscador, botón "cargando")
├── tests/                   # 49 pruebas automatizadas
├── docs/                    # decisiones técnicas y de seguridad
├── .github/workflows/ci.yml # pipeline CI/CD (GitHub Actions)
└── Dockerfile  docker-compose.yml
```

## Requerimientos de la Etapa 1 → dónde están

| Requerimiento | Implementación |
|---|---|
| RF-01 Mapeo producto ↔ URLs de competidores (1 a N) | `precios/models.py` (`ProductoCompetidor`) y la pantalla de detalle del producto |
| RF-02 Monitoreo con precio y envío por separado | `servicios/extractores.py`, modelo `PrecioCompetidor` |
| RF-03 Frecuencia configurable (6/12/24 h) | Configuración + comando `ejecutar_extraccion` |
| RF-04 Alerta por correo sobre el umbral | `servicios/comparacion.py` + `servicios/notificadores.py` |
| RF-05 Exportar Excel y PDF | `servicios/reportes.py` |
| RNF-01 Bajo acoplamiento | Adapter + Factory |
| RNF-02 Tolerancia a fallos | `servicios/extraccion.py` |
| RNF-03 Dashboard < 2 s | caché del dashboard (5 minutos) |
| Roles | `cuentas/roles.py` |
| Auditoría | `auditoria/` + `logs/auditoria.log` |

## Cómo ejecutarlo en Windows (PowerShell)

1. **Entrar a la carpeta e instalar las dependencias**
   ```powershell
   cd C:\Users\ramos\sistemaPrecios
   py -3.14 -m venv venv
   venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Crear la base de datos en MySQL** (Workbench, XAMPP o consola):
   ```sql
   CREATE DATABASE sistema_precios CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

3. **Revisar el archivo `.env`** (ya viene creado) y poner tu usuario y clave de MySQL en `DB_USER` y `DB_PASSWORD`.

4. **Crear las tablas y cargar datos de demostración**
   ```powershell
   python manage.py migrate
   python manage.py cargar_demo --password "DemoPrecios2026"
   ```
   Crea los usuarios `admin`, `analista` y `lector` (uno por rol), 4 productos y 4 tiendas simuladas.

5. **Levantar el servidor:** `python manage.py runserver` → http://127.0.0.1:8000

### Guion de demostración

1. Entrar como `admin` y presionar **Ejecutar extracción ahora** dos veces.
2. *TecnoOfertas* baja el Smart TV a $80.000 + $5.000 de envío = $85.000 → brecha **15 %** > umbral 10 % → alerta.
   El correo aparece en la consola donde corre `runserver`.
3. *TiendaCaída* responde error 500: queda "Error de captura", el proceso **sigue** con las demás tiendas y,
   al segundo error, la URL pasa a "Requiere revisión".
4. Entrar como `lector` y abrir http://127.0.0.1:8000/configuracion/ → acceso denegado (403) y queda en **Auditoría**.
5. Descargar el reporte en Excel y en PDF.

## Comandos útiles

```powershell
python manage.py ejecutar_extraccion            # extrae solo si ya pasó la frecuencia configurada
python manage.py ejecutar_extraccion --forzar   # extrae ahora
python manage.py test                           # corre las 49 pruebas
```

## Archivo .env

| Variable | Para qué sirve |
|---|---|
| `DEBUG` | `True` en tu PC; `False` en producción (activa HTTPS obligatorio y cookies seguras) |
| `SECRET_KEY` | clave secreta de Django (ya no está escrita en `settings.py`) |
| `DB_*` | conexión a MySQL (`DB_ENGINE=sqlite` para probar sin MySQL) |
| `EMAIL_*` | correo real para las alertas (opcional) |

## CI/CD

`.github/workflows/ci.yml` corre automáticamente en GitHub en cada push o pull request:
1. **calidad**: revisa el estilo del código y busca problemas de seguridad (ruff, bandit, pip-audit).
2. **pruebas**: ejecuta los 49 tests contra un MySQL real.
3. **imagen**: construye la imagen Docker.
4. **despliegue** (opcional): publica en Google Cloud Run.

## Nota ética

El extractor se identifica como bot, respeta `robots.txt`, deja una pausa entre peticiones y solo lee
páginas públicas de precios. Las tiendas de la demostración son **simuladas**: no se consulta ningún sitio real.
