# Diagramas UML

Fuentes de los diagramas del informe. Si cambia el código, se actualiza el diagrama
en el mismo commit (diagramas sincronizados con el código).

| Versión | Fecha | Cambio |
|---|---|---|
| v1 | 05/10/2026 | Diseño de la Etapa 1 (casos de uso, clases, secuencia, interacción) |
| v2 | 30/11/2026 | Sincronización con el prototipo de la Etapa 2 + diagramas de actividades, estados y componentes |
| v2.1 | 10-11/12/2026 | Correcciones de la Etapa 3: candado de extracción, extracción manual en segundo plano, caché compartida en MySQL (`cl_srv`, `sec_ext`, `act_ext`, `comp`, nuevo `sec_manual`); página de inicio pública (`cu`, `sec_dash`) |

| Archivo | Diagrama | Herramienta |
|---|---|---|
| cu.dot | Casos de uso | Graphviz |
| cl_dom.mmd / cl_srv.mmd | Clases (dominio / servicios) | Mermaid |
| sec_ext.mmd / sec_dash.mmd / sec_manual.mmd | Secuencia: extracción programada, dashboard, extracción manual | Mermaid |
| act_ext.dot / act_map.dot | Actividades | Graphviz |
| est_map.dot / est_login.dot | Estados | Graphviz |
| comp.dot | Componentes | Graphviz |

Regenerar:

    dot -Tpng -Gdpi=170 cu.dot -o cu.png
    mmdc -i cl_dom.mmd -o cl_dom.png -c mermaid-config.json -s 2.5 -b white
