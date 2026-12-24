# Cifras de la emergencia por El Niño en Manabí

Página que muestra las cifras del último informe provincial de Manabí publicado por la Secretaría Nacional de Gestión de Riesgos (SNGR). Se actualiza sola y está hecha para incrustarse en el Hub de la Sala Situacional de Manabí.

- Página: https://osbonilla.github.io/dashboard-sitrep-el-nino/
- Datos en JSON: https://osbonilla.github.io/dashboard-sitrep-el-nino/datos.json
- Fuente: [informes de situación de la SNGR](https://www.gestionderiesgos.gob.ec/sitrep-eventos-de-lluvias-por-alerta-roja/)

## Arquitectura

```mermaid
flowchart TB
    subgraph SNGR["Fuente: SNGR"]
        API["API de WordPress<br/>lista de informes"]
        PDF["Informe provincial<br/>de Manabí (PDF)"]
    end
    subgraph GH["GitHub"]
        ACT["GitHub Actions<br/>ejecuta actualizar.py"]
        REPO[("Repositorio<br/>datos.json, index.html")]
        PAGES["GitHub Pages<br/>publica la página"]
    end
    HUB["ArcGIS Hub<br/>Sala Situacional de Manabí"]

    API -->|enlace al último informe| ACT
    PDF -->|cifras| ACT
    ACT -->|commit de datos.json| REPO
    REPO -->|despliegue| PAGES
    PAGES -->|iframe| HUB
```

## Flujo del pipeline

```mermaid
flowchart TD
    A(["Horario cron o ejecución manual"]) --> B["GitHub Actions prepara Python y pypdf"]
    B --> C["Extraer: consultar la lista de la SNGR"]
    C --> D{"¿Hay un informe nuevo de Manabí?"}
    D -->|No| E(["Termina sin cambios"])
    D -->|Sí| F["Extraer: descargar el PDF"]
    F --> G["Transformar: leer las cifras"]
    G --> H{"¿Los totales cuadran?"}
    H -->|No| I(["Se detiene con error y conserva las últimas cifras válidas"])
    H -->|Sí| J["Cargar: guardar datos.json y hacer commit"]
    J --> K["GitHub Pages despliega la página"]
    K --> L(["El Hub muestra las cifras nuevas"])
```

| Etapa | Práctica | Herramienta |
|---|---|---|
| Ejecutar según el horario | Automatización (DevOps) | GitHub Actions |
| Extraer, transformar y cargar | Pipeline de datos (ETL) | Python y pypdf |
| Comprobar los totales | Validación automática | `actualizar.py` |
| Guardar cada cambio | Control de versiones | Git y GitHub |
| Publicar la página | Despliegue continuo (CD) | GitHub Pages |

Si no hay un informe nuevo, no cambia nada. Si los totales no cuadran, el proceso se detiene y quedan las últimas cifras válidas.

## Archivos

| Archivo | Función |
|---|---|
| `actualizar.py` | Busca el informe, lee el PDF y guarda las cifras |
| `datos.json` | Últimas cifras válidas. Lo genera el script; no se edita a mano |
| `index.html` | Página que lee `datos.json` y muestra las cifras |
| `.github/workflows/actualizar.yml` | Horario y pasos de la ejecución automática |

## Horario

Se define en la línea `cron` de `.github/workflows/actualizar.yml`. GitHub usa la hora UTC, que es la de Ecuador más 5 horas.

| `cron` | Hora de Ecuador |
|---|---|
| `0 15 * * *` | Todos los días a las 10:00 |
| `0 15,17,23 * * *` | Todos los días a las 10:00, 12:00 y 18:00 |
| `17,47 * * * *` | Cada 30 minutos |

GitHub puede atrasar una ejecución o saltársela. Para ejecutarlo en cualquier momento: **Actions > Actualizar datos > Run workflow**.

## Controles antes de publicar

- El PDF es un informe provincial de Manabí y su número coincide con el del enlace.
- No es más antiguo que los datos ya publicados.
- La tabla no tiene columnas desconocidas. El orden de las columnas se lee del encabezado.
- Las cifras del resumen coinciden con el total de la tabla, salvo los centros de salud.
- La suma de los cantones coincide con el total provincial.
- El total de bienes entregados coincide con el que indica el texto.

## Limitaciones de los datos

- Las cifras son preliminares y tienen la fecha de corte del informe, que aparece al pie de la página. No son en tiempo real.
- El informe provincial puede publicarse con varios días de diferencia respecto al SITREP nacional, y las cifras de ambos pueden no coincidir. Si el informe tiene dos días o más, la página lo indica.
- Los centros de salud se toman de la tabla por cantones. En el informe 42, el resumen indica 10 y la tabla suma 4.

## Incrustar la página

En una tarjeta Iframe de ArcGIS Hub, usar la dirección de la página con una altura de 560 px y el desplazamiento en Automática. En otros sitios:

```html
<iframe
  src="https://osbonilla.github.io/dashboard-sitrep-el-nino/?v=3"
  title="Cifras de la emergencia en Manabí"
  style="width:100%;height:560px;border:0"
  loading="lazy"></iframe>
```

El texto es blanco y el fondo es transparente, así que debe ir sobre un fondo oscuro. Después de cambiar el diseño, subir el número de `?v=` para que el navegador no muestre la versión anterior.

## Si algo falla

Abrir **Actions**, entrar en la ejecución en rojo y leer el paso `Run python actualizar.py`.

| Mensaje | Qué hacer |
|---|---|
| `Columnas nuevas en la tabla` | Añadir la columna a `COLUMNAS` en `actualizar.py` |
| `Resumen y tabla no coinciden` o `Los cantones suman` | Revisar el PDF: puede ser un error del informe o un cambio de formato |
| `No se encontraron informes provinciales` | Comprobar si la SNGR cambió la página o los textos de los enlaces (`API` y `ultimo_enlace`) |
| `HTTP Error` o `urlopen error` | El sitio de la SNGR no respondió. Ejecutar de nuevo más tarde |
| No hay ejecuciones recientes | GitHub pausa el horario tras 60 días sin actividad en el repositorio. Reactivarlo en **Actions** |

## Probar en una computadora

Requiere Python 3.10 o posterior.

```bash
pip install pypdf==6.17.0
python actualizar.py               # consulta el sitio de la SNGR
python actualizar.py informe.pdf   # lee un PDF local
python -m http.server 8000         # abre la página en http://localhost:8000
```

Al leer un PDF local, `datos.json` se reemplaza con las cifras de ese archivo.
