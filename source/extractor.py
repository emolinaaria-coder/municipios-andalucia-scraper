"""Fase 2: extracción de los datos de la ficha (infobox) de cada municipio."""

import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup

# (columna del dataset, regla que reconoce la etiqueta ya normalizada)
REGLAS_ETIQUETAS = [
    ("comunidad_autonoma", lambda e: "autonom" in e),
    ("provincia", lambda e: e.startswith("provincia")),
    ("comarca", lambda e: e.startswith("comarca")),
    ("partido_judicial", lambda e: e.startswith("partido judicial")),
    ("superficie", lambda e: e.startswith("superficie")),
    ("altitud", lambda e: e.startswith("altitud")),
    ("poblacion", lambda e: e.startswith("poblacion")),
    ("densidad", lambda e: e.startswith("densidad")),
    ("gentilicio", lambda e: e.startswith("gentilicio")),
    ("codigo_postal", lambda e: e.startswith("codigo postal")),
]

# Columnas en las que una celda puede traer varios valores, uno por línea.
COLUMNAS_VARIOS_VALORES = {"gentilicio", "codigo_postal"}

# Subetiquetas que heredan el sentido del bloque en el que están, p. ej.
# «Población (2024)» seguida de «• Total», o «Altitud» seguida de «• Media».
SUBETIQUETAS_GENERICAS = ("total", "media")

# Año entre paréntesis, p. ej. «17 924 hab. (2017)» o «Población (2024)».
PATRON_ANIO = re.compile(r"\([^)]*?\b((?:19|20)\d{2})\b[^)]*\)")

# Caracteres invisibles que Wikipedia usa para maquetar: espacio de ancho
# cero, marcas de dirección del texto (LRM y RLM) y BOM.
INVISIBLES = re.compile(
    "[" + "".join(chr(c) for c in (0x200B, 0x200E, 0x200F, 0xFEFF)) + "]")


def normalizar(texto):
    """Pasa una etiqueta a minúsculas, sin tildes, viñetas ni espacios dobles."""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.replace("•", " ").lower()
    return re.sub(r"\s+", " ", texto).strip()


def _columna_para(etiqueta):
    """Columna del dataset que corresponde a una etiqueta normalizada."""
    for columna, coincide in REGLAS_ETIQUETAS:
        if coincide(etiqueta):
            return columna
    return None


def _texto_celda(celda, varios_valores=False):
    """Texto de una celda sin notas al pie, elementos ocultos ni espacios raros.

    Con ``varios_valores``, lo que va en líneas o elementos de lista
    distintos (varios gentilicios o códigos postales) se separa con «; ».
    """
    # Notas al pie («[1]») y avisos entre corchetes («[cita requerida]»).
    for nota in celda.find_all("sup"):
        if "reference" in nota.get("class", []) or \
                nota.get_text(strip=True).startswith("["):
            nota.extract()
    for elemento in celda.find_all(style=True):
        if "display:none" in elemento["style"].replace(" ", "").lower():
            elemento.extract()
    if varios_valores:
        for salto in celda.find_all("br"):
            salto.replace_with(";")
        for elemento in celda.find_all("li"):
            elemento.append(";")
    texto = INVISIBLES.sub("", celda.get_text(" ", strip=True))
    texto = re.sub(r"\s+", " ", texto)  # incluye espacios duros (&nbsp;)
    texto = re.sub(r"\s+([,;:)])", r"\1", texto)  # «Sotillo , La» -> «Sotillo, La»
    texto = re.sub(r"\(\s+", "(", texto)
    texto = re.sub(r";+", ";", texto)
    texto = re.sub(r";(?=\S)", "; ", texto)
    # Un salto de línea tras «o» o «y» continúa la frase: «antuso, -sa o antense».
    texto = re.sub(r"\s(o|u|y|e); ", r" \1 ", texto)
    return texto.strip(" ;") or None


def _a_numeros(latitud, longitud):
    """Convierte un par de textos a números, o (None, None) si no se puede."""
    try:
        return float(latitud), float(longitud)
    except (TypeError, ValueError):
        return None, None


def _coordenadas(ficha, soup):
    """Latitud y longitud en grados decimales, o (None, None) si no hay."""
    for zona in (ficha, soup):  # primero la ficha; si no, toda la página
        if zona is None:
            continue
        geo = zona.select_one("span.geo")  # microformato «geo»: "lat; lon"
        if geo is not None:
            partes = re.split(r"[;,\s]+", geo.get_text(" ", strip=True))
            if len(partes) >= 2:
                return _a_numeros(partes[0], partes[1])
        mapa = zona.select_one("[data-lat][data-lon]")  # mapas interactivos
        if mapa is not None:
            return _a_numeros(mapa["data-lat"], mapa["data-lon"])
    return None, None


def _leer_ficha(ficha, fila):
    """Rellena ``fila`` con los valores de las filas etiqueta/valor de la ficha."""
    padre = ""  # última etiqueta principal: da sentido a «• Total» o «• Media»
    for tr in ficha.find_all("tr"):
        th = tr.find("th", recursive=False)
        td = tr.find("td", recursive=False)
        if th is None:
            continue
        texto_th = th.get_text(" ", strip=True)
        etiqueta = normalizar(texto_th)
        if td is None:  # cabecera de bloque, p. ej. «Población (2024)»
            padre = etiqueta
            continue
        if not texto_th.startswith("•"):
            padre = etiqueta
        elif etiqueta in SUBETIQUETAS_GENERICAS:
            etiqueta = padre
        columna = _columna_para(etiqueta)
        if columna is None or fila[columna] is not None:
            continue  # etiqueta que no interesa, o columna ya rellena
        fila[columna] = _texto_celda(td, columna in COLUMNAS_VARIOS_VALORES)
        if columna == "poblacion":
            anio = PATRON_ANIO.search(
                " ".join([padre, texto_th, fila[columna] or ""]))
            fila["anio_poblacion"] = int(anio.group(1)) if anio else None


def extraer_municipio(html, url, categoria_origen):
    """Convierte el HTML del artículo de un municipio en una fila del dataset."""
    soup = BeautifulSoup(html, "html.parser")
    titulo = soup.select_one("h1#firstHeading")
    ficha = soup.select_one("table.infobox")

    fila = {columna: None for columna, _ in REGLAS_ETIQUETAS}
    fila["nombre"] = titulo.get_text(strip=True) if titulo else None
    fila["anio_poblacion"] = None
    # Las coordenadas se leen antes de tocar las celdas: van en un elemento
    # oculto (display:none) que la limpieza de las celdas eliminaría.
    fila["latitud"], fila["longitud"] = _coordenadas(ficha, soup)
    if ficha is not None:
        _leer_ficha(ficha, fila)

    fila["categoria_origen"] = categoria_origen
    # URL canónica: si la URL pedida es una redirección, la del artículo
    # final. Así un mismo municipio no se guarda dos veces.
    canonica = soup.select_one('link[rel~="canonical"][href]')
    fila["url"] = urljoin(url, canonica["href"]) if canonica else url
    fila["fecha_extraccion"] = datetime.now(timezone.utc).isoformat(
        timespec="seconds")
    return fila
