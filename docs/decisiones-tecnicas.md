# Decisiones técnicas y de seguridad del prototipo

Documento de apoyo para el Paso 7 del informe: entorno, implementación incremental, OWASP,
Ley 21.459 y justificación de decisiones (trade-offs).

## 1. Entorno de desarrollo (7.1)

| Elemento | Decisión |
|---|---|
| Repositorio | Git + GitHub. Ramas `main` (producción), `develop` (integración) y `feature/*`. Todo cambio entra por pull request revisado por otro integrante. |
| CI/CD | GitHub Actions: calidad → pruebas con MySQL real → imagen Docker verificada y publicada en GitHub Container Registry (entrega continua). |
| Entornos | Un solo `sistemaPrecios/settings.py`. El archivo `.env` define el entorno: `DEBUG=True` (desarrollo), `DEBUG=False` (producción: HTTPS, HSTS, cookies seguras) y `manage.py test` activa el modo de pruebas. |
| Secretos | Fuera del código: `.env` en local (ignorado por Git), *GitHub Secrets* en CI y *Secret Manager* en la nube. |
| Contenedores | `Dockerfile` (usuario sin privilegios) y `docker-compose.yml` (MySQL + web + planificador) para que todos tengan el mismo entorno. |

## 2. Implementación incremental (7.2)

Sprints de 1 semana (Etapa 1), con un incremento funcional por sprint:

| Sprint | Incremento | Requerimientos |
|---|---|---|
| 1 | Modelo de datos, login y roles, mapeo de productos | RF-01, seguridad base |
| 2 | Extractores (Adapter + Factory), captura de precio y envío, tolerancia a fallos | RF-02, RNF-01, RNF-02 |
| 3 | Comparación, umbral y alertas por correo (Observer), planificador | RF-03, RF-04 |
| 4 | Dashboard con caché, exportación Excel/PDF, auditoría, CI/CD | RF-05, RNF-03 |

## 3. Patrones de diseño y principios SOLID

| Patrón (Etapa 1) | Implementación |
|---|---|
| MVC | Modelos (`models.py`), vistas/controladores (`views.py`), plantillas (`templates/`) |
| Adapter | `IExtractorPrecios` con `ExtractorGenerico` (selectores CSS) y `ExtractorJsonLd` (schema.org) |
| Factory Method | `ScraperFactory.crear(competidor)` elige el adaptador según `tipo_extractor` |
| Observer | `ServicioComparacionPrecios` notifica a `NotificadorEmail` y `NotificadorRegistro` |
| Singleton | `GestorConfiguracion` (una instancia, una fila de configuración) |

- **S**: cada servicio tiene una sola responsabilidad (extraer, comparar, notificar, reportar).
- **O**: un competidor nuevo = un adaptador nuevo registrado en la fábrica, sin tocar el resto.
- **L**: todos los adaptadores son intercambiables detrás de `IExtractorPrecios`.
- **I**: interfaces pequeñas (`interpretar`, `actualizar`).
- **D**: `ServicioExtraccion` recibe la fábrica y el cliente HTTP por parámetro → en las pruebas se inyecta un cliente falso sin red.

## 4. OWASP Top 10 (7.3)

| Riesgo | Medidas implementadas | Prueba |
|---|---|---|
| **A01 Broken Access Control** | `LoginRequiredMiddleware` (todo requiere sesión), matriz RBAC única (`roles.py`) con "denegar por defecto", decorador `requiere_permiso` en cada vista, acciones que modifican datos solo por POST con token CSRF, `get_object_or_404`. | `test_seguridad.A01ControlDeAccesoTests` |
| **A02 Cryptographic Failures** | Contraseñas con PBKDF2-SHA256 y sal; `SECRET_KEY` y credenciales por variables de entorno; en producción HTTPS obligatorio, HSTS 1 año, cookies `Secure`/`HttpOnly`, conexión TLS a MySQL. | `A02CriptografiaYCabecerasTests`, `check --deploy` en CI |
| **A03 Injection** | ORM de Django (consultas parametrizadas, sin SQL a mano); validación por lista blanca de URLs (http/https, dominio del competidor, sin credenciales) y de selectores CSS; autoescape de plantillas + Content-Security-Policy contra XSS (solo scripts propios y de Bootstrap, verificado con `integrity`); protección contra inyección de fórmulas en Excel. | `A03InyeccionTests` |
| A07 (extra) Fallas de autenticación | Bloqueo temporal tras 5 intentos fallidos, mensaje genérico, contraseñas de mínimo 10 caracteres. | `FuerzaBrutaTests` |
| A10 (extra) SSRF | El extractor no puede consultar la red interna (localhost, 10.x, 192.168.x, 169.254.169.254). | `ClienteHTTPSeguridadTests` |

## 5. Ley 21.459 de Delitos Informáticos (7.4)

La ley sanciona, entre otros, el acceso ilícito, el ataque a la integridad de datos y la interceptación ilícita.
El prototipo ayuda a **prevenir** estos delitos y a **aportar evidencia** si ocurren:

| Medida | Implementación |
|---|---|
| Logs de auditoría | `RegistroAuditoria`: inicios de sesión (exitosos, fallidos y bloqueados), accesos denegados, altas/cambios/bajas, cambios de configuración, extracciones, alertas y exportaciones, con usuario, fecha e IP. Copia en `logs/auditoria.log` (rotativo). |
| Integridad de la evidencia | La bitácora es de solo inserción: el modelo impide editar o borrar y el admin es de solo lectura. |
| Protección contra acceso no autorizado | Autenticación, roles, bloqueo por fuerza bruta, sesiones que expiran (8 h y al cerrar el navegador). |
| Documentación de medidas | Este documento + pruebas automatizadas que demuestran cada control. |
| Respeto a terceros | El scraping solo lee páginas públicas, respeta `robots.txt`, se identifica y no evade bloqueos. Se evita así cualquier conducta parecida a un acceso indebido a sistemas ajenos. |

## 6. Justificación de decisiones y trade-offs (7.5)

| Decisión | Por qué | Trade-off aceptado |
|---|---|---|
| **HTML + Bootstrap 5 + JS simple** (vs. React) | Lenguajes que el equipo ya domina; Bootstrap da un diseño ordenado y adaptable a celulares sin escribir mucho CSS. | Menos interactivo que una SPA; cada acción recarga la página. |
| **Django** (vs. Flask/FastAPI) | Trae autenticación, ORM, admin, CSRF y protecciones de seguridad listas; el equipo ya lo conoce. | Más "pesado" y con convenciones propias. |
| **MySQL** (vs. PostgreSQL) | Requisito del curso y experiencia del equipo; disponible como servicio administrado (Cloud SQL). | Menos tipos avanzados (JSON, rangos) que PostgreSQL. |
| **PyMySQL** (vs. mysqlclient) | Python puro: se instala en Windows sin compilador. | Algo más lento que el conector en C (irrelevante a esta escala). |
| **Scraping con requests + BeautifulSoup** (vs. Selenium/Playwright) | Liviano, rápido y suficiente para páginas de producto. | No ejecuta JavaScript; para tiendas que cargan el precio con JS habría que agregar otro adaptador. |
| **Adaptador JSON-LD** | Muchas tiendas publican schema.org/Product; es más estable que depender del diseño HTML. | No todas las tiendas lo publican. |
| **Montos enteros en CLP** | El peso chileno no usa decimales y así se evitan errores de redondeo. | Habría que adaptarlo para otras monedas. |
| **Brecha sobre precio + envío** | Feedback del Analista: comparar solo el precio sesga el análisis. | — |
| **Planificador por comando** (vs. Celery) | Sin infraestructura extra (Redis/colas); funciona con cron, Windows o Cloud Scheduler. | Las extracciones largas no se reparten entre varios procesos. |
| **Caché del dashboard** | Cumple RNF-03 (< 2 s) sin consultar todas las capturas en cada visita. | Datos hasta 5 min desfasados (se invalida al extraer o editar). |
| **Ética sobre "rotación de headers"** | La Etapa 1 proponía rotar headers para evitar bloqueos; se reemplazó por User-Agent honesto, pausa entre peticiones y respeto de robots.txt. | Un sitio que bloquee al bot no se podrá monitorear: se respeta su decisión. |

## 7. Cambios de la Etapa 3 (pruebas, seguridad y corrección de defectos)

| Defecto | Severidad | Corrección | Prueba de regresión |
|---|---|---|---|
| D-01 El bloqueo por intentos fallidos se contaba por separado en cada proceso de Gunicorn (12 intentos → 10 procesados) | Alta | Caché en la base de datos (`DatabaseCache`, tabla `cache_sistema`) compartida por todos los procesos | `test_defectos.D01…`, `test_integracion.CacheCompartidaTests` |
| D-02 El dashboard no se enteraba de las extracciones hechas por el planificador (datos viejos hasta 5 min) | Media | La misma caché compartida | `test_integracion.CacheCompartidaTests.test_otro_proceso_ve_la_invalidacion` |
| D-03 La extracción manual corría dentro de la petición: con muchas URLs Gunicorn la cortaba a los 60 s (HTTP 500) y la ejecución quedaba a medias; un doble clic lanzaba dos extracciones | Media | Extracción en segundo plano, candado en la base de datos (`hay_ejecucion_en_curso`) y cierre garantizado con `finally` | `test_defectos.D03…` |
| D-04 El formulario de URL ocultaba el error de dominio cuando el competidor estaba repetido | Baja | Se valida el dominio también en ese caso | `test_defectos.D04…` |
| D-05 El dashboard hacía una consulta SQL por cada URL (N+1: 808 consultas con 800 URLs) | Media | Subconsulta + carga en bloque: 9 consultas en total | `test_sistema.RendimientoTests.test_consultas_no_crecen_con_los_datos` |
| D-06 Línea duplicada en la vista de productos | Baja (mantenibilidad) | Eliminada | — |

La tabla de caché se crea sola con `python manage.py migrate` (migración `precios/0002_tabla_cache`).
