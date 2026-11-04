"""PRACT1

Scraper de las fichas de los municipios en Wikipedia en español."""

import argparse
import logging
import sys
import time

import config
from almacen import AlmacenCSV, resumir
from cliente_http import ClienteEducado, DemasiadosFallos
from extractor import extraer_municipio
from rastreador import (articulo_parecido, descubrir_municipios,
                        titulo_de_url, url_de_categoria, urls_desambiguadas)


def leer_argumentos():
    """Parámetros de línea de comandos (todos opcionales)."""
    parser = argparse.ArgumentParser(
        description="Extrae las fichas de los municipios de una categoría de "
                    "Wikipedia en español y las guarda en un CSV.")
    parser.add_argument(
        "--categoria", default=config.CATEGORIA_INICIAL,
        help='categoría de partida, sin "Categoría:" '
             '(por defecto: "%(default)s")')
    parser.add_argument(
        "--salida", default=config.RUTA_SALIDA,
        help="ruta del CSV de salida (por defecto: %(default)s)")
    parser.add_argument(
        "--max-municipios", type=int, default=0,
        help="máximo de municipios candidatos a descargar; 0 = todos "
             "(por defecto: 0)")
    parser.add_argument(
        "--retardo", type=float, default=config.RETARDO_SEGUNDOS,
        help="segundos mínimos entre peticiones (por defecto: %(default)s)")
    parser.add_argument(
        "--profundidad", type=int, default=config.PROFUNDIDAD_MAXIMA,
        help="niveles de subcategorías de provincia a explorar "
             "(por defecto: %(default)s)")
    parser.add_argument(
        "--sobrescribir", action="store_true",
        help="empieza el CSV de cero en vez de continuar el existente")
    return parser.parse_args()


def configurar_logging():
    """Mensajes por pantalla y, además, en el fichero de log."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(config.RUTA_LOG, encoding="utf-8")])


def _ficha_de_municipio(cliente, url, categoria):
    """Descarga una página y devuelve su fila si tiene ficha de municipio."""
    html = cliente.obtener(url)
    if html is None:
        return None
    try:
        fila = extraer_municipio(html, url, categoria)
    except Exception:  # pylint: disable=broad-exception-caught
        # Una ficha con un formato raro no debe parar todo el proceso.
        logging.exception("No se pudo leer la ficha de %s", url)
        return None
    return fila if fila["provincia"] else None


def _alternativas(cliente, url, categoria):
    """URLs que se prueban, en orden, si un candidato no es un municipio.

    Es un generador: la categoría del municipio solo se descarga si las
    alternativas anteriores no han servido.
    """
    yield from urls_desambiguadas(url, categoria)
    # Último recurso: el artículo de título más parecido de su categoría.
    html = cliente.obtener(url_de_categoria(titulo_de_url(url)))
    parecida = articulo_parecido(html, titulo_de_url(url)) if html else None
    if parecida:
        yield parecida


def _buscar_ficha(cliente, url, categoria, almacen):
    """Fila del municipio al que lleva un candidato.

    Devuelve (fila o None, True si el municipio ya estaba en el CSV). Si la
    página no es la ficha de un municipio (por ejemplo, «Linares» es una
    desambiguación), prueba con «Nombre (Provincia)», con «Nombre (España)»
    y, por último, con el artículo más parecido de la categoría del municipio.
    """
    fila = _ficha_de_municipio(cliente, url, categoria)
    if fila is not None:
        return fila, False
    for alternativa in _alternativas(cliente, url, categoria):
        if almacen.contiene(alternativa):
            return None, True
        logging.info("«%s» no es la ficha de un municipio: se prueba con «%s»",
                     titulo_de_url(url), titulo_de_url(alternativa))
        fila = _ficha_de_municipio(cliente, alternativa, categoria)
        if fila is not None:
            return fila, False
    return None, False


def extraer_fichas(cliente, municipios, almacen):
    """Fase 2: descarga cada candidato pendiente y guarda su fila en el CSV.

    Solo se guardan las páginas con ficha de municipio (con provincia) y
    sin repetir: si dos URLs llevan al mismo artículo, se guarda una vez.
    """
    pendientes = [(url, categoria) for url, categoria in municipios
                  if not almacen.contiene(url)]
    total = len(pendientes)
    logging.info("FASE 2: %d fichas por descargar", total)
    for i, (url, categoria) in enumerate(pendientes, start=1):
        if almacen.contiene(url):
            continue  # ya guardado en esta misma ejecución por otro camino
        fila, repetido = _buscar_ficha(cliente, url, categoria, almacen)
        if repetido or (fila is not None and almacen.contiene(fila["url"])):
            logging.info("[%d/%d] Repetido: «%s» ya está en el CSV", i, total,
                         fila["nombre"] if fila else titulo_de_url(url))
        elif fila is None:
            logging.warning("[%d/%d] Descartado: «%s» no tiene ficha de "
                            "municipio", i, total, titulo_de_url(url))
        else:
            almacen.guardar(fila)
            logging.info("[%d/%d] %s · %s", i, total, fila["nombre"],
                         fila["provincia"])


def main():
    """Ejecuta las dos fases del scraping."""
    args = leer_argumentos()
    configurar_logging()
    inicio = time.time()
    if not config.CONTACTO:
        logging.warning("CONTACTO está vacío en source/config.py: Wikimedia "
                        "pide un User-Agent con un correo o URL de contacto")

    cliente = ClienteEducado(retardo=args.retardo)
    url_inicial = url_de_categoria(args.categoria)
    if not cliente.permitido(url_inicial):
        logging.error("robots.txt no permite rastrear %s", url_inicial)
        return 1

    try:
        # Fase 1: descubrimiento de enlaces por el árbol de categorías.
        logging.info("FASE 1: buscando municipios desde %s", url_inicial)
        municipios = descubrir_municipios(cliente, url_inicial,
                                          args.profundidad,
                                          args.max_municipios)
        logging.info("Candidatos encontrados: %d", len(municipios))
        if not municipios:
            logging.error("No se encontró ningún municipio: revisa la "
                          "categoría")
            return 1

        # Fase 2: descarga y extracción de la ficha de cada municipio.
        with AlmacenCSV(args.salida, config.CAMPOS,
                        args.sobrescribir) as almacen:
            extraer_fichas(cliente, municipios, almacen)
    except DemasiadosFallos as error:
        logging.error("%s: se detiene para no insistir. Si lo vuelves a "
                      "lanzar más tarde, continúa donde lo dejó.", error)
        return 1

    logging.info("Terminado en %.1f min", (time.time() - inicio) / 60)
    resumir(args.salida, config.CAMPOS)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        logging.warning("Interrumpido. Si lo vuelves a lanzar con los mismos "
                        "parámetros, continúa donde lo dejó.")
        sys.exit(130)
