"""Guardado incremental del dataset en CSV, con posibilidad de reanudar.

Cada fila se escribe en disco en cuanto se extrae, así que si la ejecución
se corta no se pierde nada. Al relanzar el script se leen las URLs que ya
están en el CSV y se saltan, en lugar de volver a pedirlas al servidor.
"""

import csv
import logging
import os
from collections import Counter
from urllib.parse import unquote

log = logging.getLogger(__name__)


def _clave(url):
    """URL normalizada, para comparar sin depender de cómo se codificó."""
    return unquote(url or "")


class AlmacenCSV:
    """Escribe filas (diccionarios) en un CSV UTF-8. Se usa con ``with``."""

    def __init__(self, ruta, columnas, sobrescribir=False):
        self._claves = set()
        carpeta = os.path.dirname(ruta)
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)

        reanudar = (not sobrescribir and os.path.exists(ruta)
                    and os.path.getsize(ruta) > 0)
        if reanudar:
            with open(ruta, newline="", encoding="utf-8") as fichero:
                self._claves = {_clave(fila.get("url"))
                                for fila in csv.DictReader(fichero)}
            log.info("Reanudando: %d municipios ya estaban en %s",
                     len(self._claves), ruta)

        # El fichero sigue abierto mientras dura el «with» y se cierra en
        # __exit__, aunque la ejecución se interrumpa.
        self._fichero = open(  # pylint: disable=consider-using-with
            ruta, "a" if reanudar else "w", newline="", encoding="utf-8")
        self._escritor = csv.DictWriter(self._fichero, fieldnames=columnas,
                                        extrasaction="ignore")
        if not reanudar:
            self._escritor.writeheader()

    def contiene(self, url):
        """True si ya hay una fila con esa URL en el CSV."""
        return _clave(url) in self._claves

    def guardar(self, fila):
        """Añade una fila al CSV y la vuelca a disco inmediatamente."""
        self._escritor.writerow(fila)
        self._fichero.flush()
        self._claves.add(_clave(fila["url"]))

    def __enter__(self):
        return self

    def __exit__(self, *excepcion):
        self._fichero.close()


def resumir(ruta, columnas):
    """Muestra cuántos municipios hay por provincia y cuántas celdas hay
    rellenas en cada columna: una primera comprobación de la calidad."""
    with open(ruta, newline="", encoding="utf-8") as fichero:
        filas = list(csv.DictReader(fichero))
    log.info("Resumen de %s: %d municipios", ruta, len(filas))
    for provincia, total in sorted(Counter(f.get("provincia") or "(vacía)"
                                           for f in filas).items()):
        log.info("  provincia %-25s %4d", provincia, total)
    for columna in columnas:
        rellenas = sum(1 for fila in filas if fila.get(columna))
        log.info("  columna %-27s %4d de %d rellenas", columna, rellenas,
                 len(filas))
