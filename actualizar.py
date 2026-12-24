"""Busca el último informe provincial de Manabí de la SNGR, lee su PDF y guarda datos.json.

pip install pypdf==6.17.0
python actualizar.py               consulta el sitio de la SNGR
python actualizar.py archivo.pdf   lee un PDF local
"""
import html, io, json, re, sys, time, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from pypdf import PdfReader

API = "https://www.gestionderiesgos.gob.ec/wp-json/wp/v2/posts/79514?_fields=modified,content"
PAGINA = "https://www.gestionderiesgos.gob.ec/sitrep-eventos-de-lluvias-por-alerta-roja/"
SALIDA = Path(__file__).with_name("datos.json")
INFORME = "provincial-manabi"

CANTONES = ["24 de Mayo", "Bolivar", "Chone", "El Carmen", "Flavio Alfaro", "Jama", "Jaramijo",
    "Jipijapa", "Junin", "Manta", "Montecristi", "Olmedo", "Pajan", "Pedernales", "Pichincha",
    "Portoviejo", "Puerto Lopez", "Rocafuerte", "San Vicente", "Santa Ana", "Sucre", "Tosagua"]
# Títulos de la tabla por cantones, sin tildes. El orden se lee del encabezado del PDF.
COLUMNAS = {
    "eventos": "Nro. de eventos", "fallecidas": "Personas fallecidas", "heridas": "Personas heridas",
    "extraviadas": "Personas extraviadas", "impactadas": "Personas impactadas",
    "afectadas": "Personas afectadas", "damnificadas": "Personas damnificadas",
    "familias_afectadas": "Familias afectadas", "familias_damnificadas": "Familias damnificadas",
    "viviendas_afectadas": "Viviendas afectadas", "viviendas_destruidas": "Viviendas destruidas",
    "puentes_afectados": "Puentes afectados", "puentes_destruidos": "Puentes destruidos",
    "privados_afectados": "Bienes privados afectados", "privados_destruidos": "Bienes privados destruidos",
    "publicos_afectados": "Bienes publicos afectados", "publicos_destruidos": "Bienes publicos destruidos",
    "centros_salud": "Centros de salud afectados", "km_vias": "Km vias afectadas",
    "hectareas_afectadas": "Hectareas afectadas", "hectareas_perdidas": "Hectareas perdidas",
    "animales_afectados": "Animales afectados", "animales_muertos": "Animales muertos"}
# Cifras que muestra la página, con su título en el resumen del informe
RESUMEN = {
    "fallecidas": "Personas Fallecidas", "heridas": "Personas Heridas",
    "extraviadas": "Personas Extraviadas", "afectadas": "Personas Afectadas",
    "damnificadas": "Personas Damnificadas", "familias_afectadas": "Familias Afectadas",
    "familias_damnificadas": "Familias Damnificadas", "viviendas_afectadas": "Viviendas Afectadas",
    "viviendas_destruidas": "Viviendas Destruidas", "puentes_afectados": "Puentes Afectados",
    "puentes_destruidos": "Puentes Destruidos", "km_vias": "Km Vias Afectadas"}
CELDA = r"(?:-|\d[\d.,]*)"


def exigir(condicion, mensaje):
    if not condicion:
        raise ValueError(mensaje)


def numero(s):
    s = s.strip(".,").replace(".", "").replace(",", ".")
    if s in ("-", ""):
        return 0
    return float(s) if "." in s else int(s)


def buscar(patron, texto, que):
    m = re.search(patron, texto, re.I)
    exigir(m, f"No se encontró: {que}")
    return m


def tramo(texto, inicio, fin):
    return buscar(inicio + "(.*?)" + fin, texto, f"sección {inicio}").group(1)


def fila(texto, nombre, n):
    m = buscar(rf"(?<!\w){nombre}((?: {CELDA}){{{n}}})(?= |$)", texto, f"fila {nombre}")
    return [numero(x) for x in m.group(1).split()]


def sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))


def leer_encabezado(detalle):
    """Devuelve las columnas en el orden en que aparecen en la tabla."""
    titulos = buscar(r"(Nro\. de eventos.*?) 1 (?:" + "|".join(CANTONES) + ") ",
                     detalle, "encabezado de la tabla").group(1)
    halladas = sorted((m.start(), c) for c, nombre in COLUMNAS.items()
                      if (m := re.search(re.escape(nombre), titulos, re.I)))
    sobra = titulos
    for _, c in halladas:
        sobra = re.sub(re.escape(COLUMNAS[c]), "", sobra, count=1, flags=re.I)
    exigir(not sobra.strip(), f"Columnas nuevas en la tabla: {sobra.strip()[:80]}")
    return [c for _, c in halladas]


def leer_pdf(contenido):
    return leer_texto(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(contenido)).pages))


def leer_texto(t):
    t = sin_tildes(re.sub("[\u2060\u200b\u00ad\ufeff]", "", t))
    t = re.sub(r"\s+", " ", t)
    # Quita el encabezado que se repite en cada página
    t = re.sub(r"Secretaria Nacional De Gestion de Riesgos Direccion de Monitoreo de Eventos "
               r"Adversos Fecha y hora de publicacion:.{0,80}?pagina \d+ de \d+ ", "", t, flags=re.I)

    buscar(r"INFORME DE SITUACION PROVINCIAL ?[–-] ?MANABI", t, "título del informe provincial de Manabí")
    num = int(buscar(r"SitRep (\d+) ?[–-]", t, "número de informe").group(1))
    d, m, a, h, mi = map(int, buscar(
        r"hasta el (\d\d)/(\d\d)/(\d{4}),? ?[–-]? ?(\d\d):(\d\d)", t, "fecha de corte").groups())
    corte = datetime(a, m, d, h, mi, tzinfo=timezone(timedelta(hours=-5)))

    danos = tramo(t, "Afectacion a Personas", r"4\. Detalle")
    detalle = tramo(t, r"4\. Detalle de afectaciones por cantones", "Recurrencia de eventos")
    ayuda = tramo(t, r"6\. Asistencia Humanitaria", r"(?:El resto del SNDGIRD|7\. Declaratorias)")

    total = {c: numero(buscar(rf"{nombre} ?: ?({CELDA})", danos, nombre).group(1))
             for c, nombre in RESUMEN.items()}
    total["eventos"] = numero(buscar(r"se han registrado ([\d.]+) eventos", t, "eventos").group(1))
    total["impactadas"] = total["afectadas"] + total["damnificadas"]
    total["familias_beneficiadas"], total["beneficiadas"], total["bienes_sngr"] = fila(ayuda, "Total general", 3)

    # Controles: si algo no cuadra, no se publica nada
    columnas = leer_encabezado(detalle)
    faltan = [c for c in [*total, "centros_salud"] if c in COLUMNAS and c not in columnas]
    exigir(not faltan, f"Faltan columnas en la tabla: {faltan}")
    general = dict(zip(columnas, fila(detalle, "Total general", len(columnas))))
    cantones = [dict(zip(columnas, fila(detalle, rf"\d+ {c}", len(columnas)))) for c in CANTONES
                if re.search(rf"(?<!\w)\d+ {c} {CELDA} {CELDA} {CELDA}", detalle, re.I)]
    for c in columnas:
        if c in total:
            exigir(general[c] == total[c], f"Resumen y tabla no coinciden en {c}")
        suma = sum(x[c] for x in cantones)
        margen = 0.15 if c in ("km_vias", "hectareas_afectadas", "hectareas_perdidas") else 0  # redondeo
        exigir(abs(suma - general[c]) <= margen, f"Los cantones suman {suma} en {c} y el total es {general[c]}")
    # El resumen del informe 42 dice 10 centros de salud y la tabla suma 4: se usa la tabla
    total["centros_salud"] = general["centros_salud"]
    bienes = numero(buscar(r"un total de ([\d.]+) bienes", ayuda, "bienes").group(1))
    exigir(bienes == total["bienes_sngr"], "No coincide el total de bienes entregados")

    return {"informe": INFORME, "numero": num, "corte": corte.isoformat(), "total": total}


def descargar(url):
    for intento in range(3):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": "dashboard-el-nino/1.0"})
            with urllib.request.urlopen(pedido, timeout=60) as r:
                return r.read()
        except OSError:
            if intento == 2:
                raise
            time.sleep(10)


def ultimo_enlace(contenido):
    """Busca por el texto del enlace, porque los nombres de los archivos cambian."""
    halladas = []
    for url, texto in re.findall(r"<a\s[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", contenido, re.I | re.S):
        texto = re.sub(r"\s+", " ", sin_tildes(html.unescape(re.sub("<[^>]+>", "", texto)))).strip()
        m = re.match(r"Informe de Situacion No\. ?(\d+) Manabi\b", texto, re.I)
        url = html.unescape(url)
        if m and re.match(r"https://www\.gestionderiesgos\.gob\.ec/wp-content/uploads/.+\.pdf$", url, re.I):
            halladas.append((int(m.group(1)), url))
    exigir(halladas, "No se encontraron informes provinciales de Manabí")
    num = max(n for n, _ in halladas)
    return next(u for n, u in halladas if n == num), num


def guardar(datos):
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Guardado informe {datos['numero']} de Manabí con corte {datos['corte']}")


def main():
    if len(sys.argv) > 1:
        return guardar({**leer_pdf(Path(sys.argv[1]).read_bytes()), "pdf": PAGINA})
    anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    if anterior.get("informe") != INFORME:
        anterior = {}
    url, num = ultimo_enlace(json.loads(descargar(API))["content"]["rendered"])
    if url == anterior.get("pdf"):
        return print(f"Sin cambios: el último sigue siendo el informe {num} de Manabí")
    datos = leer_pdf(descargar(url))
    exigir(datos["numero"] == num, f"El enlace dice {num} y el PDF dice {datos['numero']}")
    exigir(datos["corte"] >= anterior.get("corte", ""), "El PDF es más antiguo que los datos publicados")
    guardar({**datos, "pdf": url})


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as e:
        sys.exit(f"ERROR: {e}. Se conserva el datos.json anterior.")
