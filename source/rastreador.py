"""Fase 1: descubrimiento de enlaces y navegación autónoma por categorías.

En Wikipedia en español muchos municipios tienen categoría propia (por
ejemplo, «Categoría:Bailén»). En ese caso, en la categoría de la provincia
no aparece el artículo, sino esa subcategoría, y el artículo del municipio
es el que tiene su mismo título. Otros están en subcategorías como
«Municipios costeros de la provincia de Málaga», que también se exploran."""

import logging
import re
from collections import Counter, deque
from difflib import SequenceMatcher
from urllib.parse import quote, unquote, urljoin

from bs4 import BeautifulSoup

import config

log = logging.getLogger(__name__)

PREFIJO_CATEGORIA = "Categoría:"
# Caracteres que MediaWiki deja sin codificar en sus URLs, para construir
# las URLs igual que las enlaza la propia Wikipedia.
SEGUROS_MEDIAWIKI = ";@$!*(),/~:"
# Parecido mínimo entre el nombre de una categoría y el título de su artículo.
PARECIDO_MINIMO = 0.8


# URLs y títulos

def url_de_titulo(titulo):
    """URL de una página a partir de su título ("Castellar (Jaén)")."""
    ruta = quote(titulo.strip().replace(" ", "_"), safe=SEGUROS_MEDIAWIKI)
    return config.URL_BASE + "/wiki/" + ruta


def url_de_categoria(nombre_categoria):
    """URL de una categoría a partir de su nombre ("Municipios de Andalucía")."""
    return url_de_titulo(PREFIJO_CATEGORIA + nombre_categoria.strip())


def titulo_de_url(url):
    """Título de una página a partir de su URL ("Castellar (Jaén)")."""
    return unquote(url.rsplit("/wiki/", 1)[-1]).replace("_", " ")


def provincia_de_categoria(categoria):
    """«Municipios costeros de la provincia de Córdoba (España)» -> «Córdoba»."""
    coincidencia = re.search(r"provincia de (.+)$", categoria)
    if coincidencia is None:
        return None
    return re.sub(r"\s*\(.*\)$", "", coincidencia.group(1)).strip()


# Alternativas para la fase 2

def urls_desambiguadas(url, categoria):
    """URLs «Nombre (Provincia)» y «Nombre (España)» de un candidato.

    Es como Wikipedia distingue los municipios cuyo nombre coincide con otra
    página: «Linares» es una página de desambiguación y el artículo del
    municipio es «Linares (Jaén)»; «Archidona» lleva a «Archidona (España)».
    """
    titulo = titulo_de_url(url)
    if titulo.endswith(")"):
        return []
    provincia = provincia_de_categoria(categoria)
    sufijos = ([provincia] if provincia else []) + ["España"]
    return [url_de_titulo(f"{titulo} ({sufijo})") for sufijo in sufijos]


def articulo_parecido(html, nombre):
    """URL del artículo de una categoría cuyo título más se parece a ``nombre``.

    Último recurso cuando la categoría de un municipio no se llama igual que
    su artículo («Santa Bárbara de la Casa» frente a «Santa Bárbara de Casa»).
    """
    soup = BeautifulSoup(html, "html.parser")
    titulos = [enlace["title"] for enlace in soup.select("#mw-pages li a[title]")
               if _es_articulo(enlace["title"])]
    if not titulos:
        return None

    def parecido(titulo):
        return SequenceMatcher(None, titulo.lower(), nombre.lower()).ratio()

    mejor = max(titulos, key=parecido)
    return url_de_titulo(mejor) if parecido(mejor) >= PARECIDO_MINIMO else None


# Lectura de las páginas de categoría
def _es_articulo(titulo):
    """True si el enlace es un artículo (no un anexo, plantilla, etc.)."""
    return bool(titulo) and not titulo.startswith(config.ESPACIOS_EXCLUIDOS)


def _se_explora(titulo):
    """True si es una subcategoría de municipios actuales que hay que recorrer."""
    return (titulo.startswith(config.FILTRO_SUBCATEGORIAS)
            and not any(palabra in titulo.lower()
                        for palabra in config.PALABRAS_NO_ACTUALES))


def _es_categoria_de_municipio(nombre):
    """True si una subcategoría parece la de un municipio (p. ej. «Bailén»)."""
    nombre = nombre.lower()
    return not any(palabra in nombre for palabra in config.PALABRAS_NO_MUNICIPIO)


def _titulo_pagina(soup):
    """Título de la página (h1) sin el prefijo «Categoría:»."""
    cabecera = soup.select_one("h1#firstHeading")
    titulo = cabecera.get_text(strip=True) if cabecera else ""
    if titulo.startswith(PREFIJO_CATEGORIA):
        titulo = titulo[len(PREFIJO_CATEGORIA):]
    return titulo


def _articulos(soup):
    """URLs de los artículos que lista la categoría (bloque «Páginas»)."""
    return [url_de_titulo(enlace["title"])
            for enlace in soup.select("#mw-pages li a[title]")
            if _es_articulo(enlace["title"])]


def _articulos_de_subcategorias(soup):
    """URL del artículo de cada subcategoría de municipio (mismo título)."""
    urls = []
    for enlace in soup.select("#mw-subcategories a[title]"):
        titulo = enlace["title"]
        if titulo.startswith(PREFIJO_CATEGORIA) and not _se_explora(titulo):
            nombre = titulo[len(PREFIJO_CATEGORIA):]
            if _es_categoria_de_municipio(nombre):
                urls.append(url_de_titulo(nombre))
    return urls


def _candidatos(soup, nivel):
    """Nombre de la categoría y URLs de sus posibles municipios, sin repetir."""
    categoria = _titulo_pagina(soup)
    articulos = _articulos(soup)
    de_subcategorias = _articulos_de_subcategorias(soup)
    log.info("Categoría «%s» (nivel %d): %d artículos y %d subcategorías de "
             "municipio", categoria, nivel, len(articulos),
             len(de_subcategorias))
    return categoria, list(dict.fromkeys(articulos + de_subcategorias))


def _categorias_siguientes(soup, nivel, profundidad_maxima):
    """Páginas de categoría que quedan por visitar, como [(url, nivel)]."""
    siguientes = []
    # Paginación: con más de 200 páginas aparece el enlace «página siguiente».
    for enlace in soup.select("#mw-pages a[href]"):
        if enlace.get_text(strip=True) == "página siguiente":
            siguientes.append((urljoin(config.URL_BASE, enlace["href"]), nivel))
            break
    # Subcategorías de municipios actuales, sin pasar de la profundidad máxima.
    if nivel < profundidad_maxima:
        for enlace in soup.select("#mw-subcategories a[title]"):
            if _se_explora(enlace["title"]):
                siguientes.append((url_de_titulo(enlace["title"]), nivel + 1))
    return siguientes


# Recorrido

def descubrir_municipios(cliente, url_inicial, profundidad_maxima, limite=0):
    """Recorre las categorías y devuelve [(url_articulo, categoria), ...].

    No hay duplicados: si un municipio aparece varias veces, se queda con
    la primera categoría en la que se encontró. ``limite`` > 0 corta la
    búsqueda en cuanto hay suficientes candidatos (útil para pruebas).
    """
    cola = deque([(url_inicial, 0)])  # (url de la categoría, nivel)
    visitadas = set()
    encontrados = {}  # url del artículo -> categoría donde apareció

    while cola:
        url, nivel = cola.popleft()
        if url in visitadas:
            continue
        visitadas.add(url)

        html = cliente.obtener(url)
        if html is None:
            continue
        soup = BeautifulSoup(html, "html.parser")
        categoria, candidatos = _candidatos(soup, nivel)
        for candidato in candidatos:
            encontrados.setdefault(candidato, categoria)

        if limite and len(encontrados) >= limite:
            break
        cola.extend(_categorias_siguientes(soup, nivel, profundidad_maxima))

    municipios = list(encontrados.items())
    if limite:
        municipios = municipios[:limite]
    _resumen(municipios)
    return municipios


def _resumen(municipios):
    """Candidatos por categoría, para comprobar que no falta ninguna provincia."""
    for categoria, total in Counter(c for _, c in municipios).items():
        log.info("  %-50s %4d candidatos", categoria, total)
