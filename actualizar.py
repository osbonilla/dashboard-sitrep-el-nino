"""Busca el último SITREP nacional de la SNGR, lee su PDF y guarda datos.json.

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

PROVINCIAS = ["Azuay", "Bolívar", "Cañar", "Carchi", "Chimborazo", "Cotopaxi", "El Oro",
    "Esmeraldas", "Galápagos", "Guayas", "Imbabura", "Loja", "Los Ríos", "Manabí",
    "Morona Santiago", "Napo", "Orellana", "Pastaza", "Pichincha", "Santa Elena",
    "Sto Domingo", "Sucumbíos", "Tungurahua", "Zamora Chinchipe"]
TIPOS = ["Inundación", "Deslizamiento", "Lluvias intensas", "Erosión hídrica", "Vendaval",
    "Aluvión (flujos)", "Hundimiento", "Caídas (colapso)", "Tormenta eléctrica", "Granizada",
    "Exceso humedad", "Reptación", "Torbellino"]
COLUMNAS = ["eventos", "fallecidas", "heridas", "impactadas", "afectadas", "damnificadas",
    "familias_afectadas", "familias_damnificadas", "viviendas_afectadas", "viviendas_destruidas",
    "puentes_afectados", "puentes_destruidos", "privados_afectados", "privados_destruidos",
    "publicos_afectados", "publicos_destruidos", "centros_salud", "km_vias",
    "hectareas_afectadas", "hectareas_perdidas", "animales_afectados", "animales_muertos"]
RESUMEN = {
    "fallecidas": "Personas Fallecidas", "heridas": "Personas Heridas",
    "extraviadas": "Personas Extraviadas", "afectadas": "Personas Afectadas",
    "damnificadas": "Personas Damnificadas", "familias_afectadas": "Familias Afectadas",
    "familias_damnificadas": "Familias Damnificadas", "viviendas_afectadas": "Viviendas Afectadas",
    "viviendas_destruidas": "Viviendas Destruidas", "puentes_afectados": "Puentes Afectados",
    "puentes_destruidos": "Puentes Destruidos", "km_vias": "Km Vías Afectadas",
    "centros_salud": "Centros Salud Afectados",
    "escuelas_infraestructura": "Instituciones Educativas Afectadas a la Infraestructura",
    "hectareas_afectadas": "Hectáreas Afectadas", "hectareas_perdidas": "Hectáreas Perdidas",
    "privados_afectados": "Bienes Privados Afectados", "privados_destruidos": "Bienes Privados Destruidos",
    "publicos_afectados": "Bienes Públicos Afectados", "publicos_destruidos": "Bienes Públicos Destruidos",
    "animales_afectados": "Animales Afectados", "animales_muertos": "Animales Muertos"}
AYUDA = ["familias_beneficiadas", "beneficiadas", "bienes_sngr"]
CELDA = r"(?:-|\d[\d.,]*)"


def exigir(condicion, mensaje):
    if not condicion:
        raise ValueError(mensaje)


def numero(s):
    s = s.strip(".,")
    if s in ("-", ""):
        return 0
    s = s.replace(".", "").replace(",", ".")
    return float(s) if "." in s else int(s)


def buscar(patron, texto, que):
    m = re.search(patron, texto, re.I)
    exigir(m, f"No se encontró: {que}")
    return m


def tramo(texto, inicio, fin):
    return buscar(inicio + r"(.*?)" + fin, texto, f"sección {inicio}").group(1)


def fila(texto, nombre, n):
    nombre = re.escape(nombre).replace(r"\ ", r"\s+")
    m = buscar(rf"(?<!\w){nombre}((?: {CELDA}){{{n}}})(?= |$)", texto, f"fila {nombre}")
    return [numero(x) for x in m.group(1).split()]


def extraviadas(t, provincia, total):
    """La tabla no trae este dato: sale de la nota al pie. Si la nota no es clara, devuelve None."""
    if total == 0:
        return 0
    nota = re.search(r"DINASED,(.*?)4\. Detalle", t, re.I)
    partes = re.findall(r"(\d+) extraviad[oa]s?\b(.*?)(?=\d+ extraviad|$)", nota.group(1) if nota else "", re.I)
    if sum(int(n) for n, _ in partes) != total:
        return None
    return sum(int(n) for n, texto in partes if provincia.lower() in texto.lower())


def leer_pdf(contenido):
    t = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(contenido)).pages)
    t = re.sub("[\u2060\u200b\u00ad\ufeff]", "", unicodedata.normalize("NFC", t))
    t = re.sub(r"\s+", " ", t)
    # Quita el encabezado que se repite en cada página
    t = re.sub(r"Secretaría Nacional De Gestión de Riesgos Dirección de Monitoreo de Eventos "
               r"Adversos Fecha y hora de publicación:.{0,80}?página \d+ de \d+ ", "", t, flags=re.I)

    num = int(buscar(r"SitRep (\d+) ?[–-]", t, "número de SITREP").group(1))
    d, m, a, h, mi = map(int, buscar(
        r"hasta el (\d\d)/(\d\d)/(\d{4}),? ?[–-]? ?(\d\d):(\d\d)", t, "fecha de corte").groups())
    corte = datetime(a, m, d, h, mi, tzinfo=timezone(timedelta(hours=-5)))

    eventos = tramo(t, r"3\. Eventos Adversos y Afectaciones", r"Por los eventos detallados")
    danos = tramo(t, r"Afectación a Personas", r"Nota aclaratoria")
    detalle = tramo(t, r"4\. Detalle de afectaciones por provincias", r"Recurrencia de eventos")
    ayuda = tramo(t, r"6\. Asistencia Humanitaria", r"El resto del SNDGIRD")

    total = {k: numero(buscar(re.escape(v).replace(r"\ ", r"\s+") + rf": ({CELDA})", danos, v).group(1))
             for k, v in RESUMEN.items()}
    exigir(all(e.lower() in eventos.lower() for e in TIPOS), "Cambiaron los tipos de evento")
    fila_tipos = fila(eventos, "Total general", len(TIPOS) + 1)
    total["eventos"] = fila_tipos[-1]
    total["impactadas"] = total["afectadas"] + total["damnificadas"]
    total.update(zip(AYUDA, fila(ayuda, "Total general", 3)))
    lugares = buscar(r"afectando a ([\d.]+) provincias, ([\d.]+) cantones y ([\d.]+) parroquias", t, "territorios")
    total["provincias"], total["cantones"], total["parroquias"] = map(numero, lugares.groups())
    provincias = [{"nombre": p, **dict(zip(COLUMNAS, fila(detalle, p, 22)))} for p in PROVINCIAS
                  if re.search(re.escape(p).replace(r"\ ", r"\s+") + rf" {CELDA} {CELDA} {CELDA}", detalle, re.I)]

    for p in provincias:
        tiene = re.search(re.escape(p["nombre"]).replace(r"\ ", r"\s+") + r" \d", ayuda, re.I)
        p.update(zip(AYUDA, fila(ayuda, p["nombre"], 3) if tiene else [0, 0, 0]))
        p["extraviadas"] = extraviadas(t, p["nombre"], total["extraviadas"])

    # Controles: si algo no cuadra, no se publica nada
    exigir(sum(fila_tipos[:-1]) == total["eventos"], "Los tipos no suman el total de eventos")
    general = dict(zip(COLUMNAS, fila(detalle, "Total general", 22)))
    for c in COLUMNAS:
        exigir(general[c] == total[c], f"Resumen y tabla no coinciden en {c}")
    for c in COLUMNAS + AYUDA:
        suma = sum(p[c] for p in provincias)
        margen = 0.15 if c in ("km_vias", "hectareas_afectadas", "hectareas_perdidas") else 0  # redondeo
        exigir(abs(suma - total[c]) <= margen, f"Las provincias suman {suma} en {c} y el total es {total[c]}")
    bienes = numero(buscar(r"un total de ([\d.]+) bienes", ayuda, "bienes").group(1))
    exigir(bienes == total["bienes_sngr"], "No coincide el total de bienes entregados")

    return {"sitrep": num, "corte": corte.isoformat(), "total": total,
            "tipos": [{"nombre": n, "eventos": v} for n, v in zip(TIPOS, fila_tipos)],
            "provincias": sorted(provincias, key=lambda p: -p["impactadas"])}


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
    base = r"https://www\.gestionderiesgos\.gob\.ec/wp-content/uploads/[^\"'<>\s]+/"
    enlaces = re.findall(rf"href=[\"']({base}SitRep[_-]No[_-](\d+)[_-]Lluvias[_-]\d[^\"'<>\s]*\.pdf)",
                         tramo_nacional(contenido), re.I)
    exigir(enlaces, "No se encontraron enlaces a SITREP nacionales")
    return max(((html.unescape(u), int(n)) for u, n in enlaces), key=lambda x: x[1])


def tramo_nacional(contenido):
    return re.split(r"SITREP PROVINCIALES", contenido, maxsplit=1, flags=re.I)[0]


def guardar(datos):
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Guardado SITREP {datos['sitrep']} con corte {datos['corte']}")


def main():
    if len(sys.argv) > 1:
        datos = leer_pdf(Path(sys.argv[1]).read_bytes())
        return guardar({**datos, "pdf": PAGINA})
    anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    url, num = ultimo_enlace(json.loads(descargar(API))["content"]["rendered"])
    if url == anterior.get("pdf"):
        return print(f"Sin cambios: el último sigue siendo el SITREP {num}")
    datos = leer_pdf(descargar(url))
    exigir(datos["sitrep"] == num, f"El enlace dice {num} y el PDF dice {datos['sitrep']}")
    exigir(datos["corte"] >= anterior.get("corte", ""), "El PDF es más antiguo que los datos publicados")
    guardar({**datos, "pdf": url})


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as e:
        sys.exit(f"ERROR: {e}. Se conserva el datos.json anterior.")
