"""Configuración del scraper de municipios (PRA1 · M2.851, UOC)."""

import requests

# Web objetivo

URL_BASE = "https://es.wikipedia.org"

# Categoría de Wikipedia desde la que empieza la navegación, sin el prefijo
# "Categoría:". Sus subcategorías son las provincias y, dentro de cada una,
# están los municipios.
CATEGORIA_INICIAL = "Municipios de Andalucía"

# Subcategorías que se exploran como categorías: las de municipios, como
# «Municipios de la provincia de Jaén» o «Municipios costeros de la
# provincia de Málaga», salvo las de municipios que ya no existen.
FILTRO_SUBCATEGORIAS = "Categoría:Municipios "
PALABRAS_NO_ACTUALES = ("desaparecid", "antiguo", "extint", "históric")

# Niveles de subcategorías que se exploran: 0 = solo la categoría inicial,
# 1 = también sus subcategorías (las provincias), 2 = un nivel más (p. ej.
# «Municipios costeros de la provincia de Málaga»).
PROFUNDIDAD_MAXIMA = 2

# El resto de subcategorías suelen ser la categoría propia de un municipio
# (p. ej. «Categoría:Bailén»), cuyo artículo tiene el mismo título. Las que
# contienen alguna de estas palabras son temáticas y se ignoran (p. ej.
# «Personas de la provincia de Jaén por localidad»).
PALABRAS_NO_MUNICIPIO = ("municipios", "provincia", "personas", "anexos")

# Prefijos de páginas que no son artículos de municipios y se descartan.
ESPACIOS_EXCLUIDOS = ("Anexo:", "Categoría:", "Plantilla:", "Archivo:",
                      "Wikipedia:", "Portal:", "Ayuda:", "Usuario:",
                      "Wikiproyecto:", "Especial:")

# Identificación y uso responsable 

# Wikimedia pide que los scripts se identifiquen con un User-Agent propio:
# nombre/versión, una forma de contacto y la librería utilizada.
# https://meta.wikimedia.org/wiki/User-Agent_policy
CONTACTO: correo electrónico (pon el tuyo antes de ejecutar)
CONTACTO = "tu-correo@ejemplo.com"

_IDENTIFICACION = "practica academica M2.851 UOC"
if CONTACTO:
    _IDENTIFICACION += "; " + CONTACTO
USER_AGENT = (f"PRA1-UOC-MunicipiosBot/1.0 ({_IDENTIFICACION}) "
              f"python-requests/{requests.__version__}")

RETARDO_SEGUNDOS = 1.0    # pausa mínima entre peticiones (+ hasta un 50 % al azar)
MAX_REINTENTOS = 3        # reintentos ante errores 429/5xx o fallos de conexión
TIMEOUT_SEGUNDOS = 20     # tiempo máximo de espera de cada petición
MAX_FALLOS_SEGUIDOS = 5   # descargas fallidas seguidas tras las que se para

# Salida

RUTA_SALIDA = "dataset/municipios_andalucia.csv"
RUTA_LOG = "scraper.log"

# Columnas del CSV, en orden.
CAMPOS = [
    "nombre", "comunidad_autonoma", "provincia", "comarca", "partido_judicial",
    "superficie", "altitud", "poblacion", "anio_poblacion", "densidad",
    "gentilicio", "codigo_postal", "latitud", "longitud",
    "categoria_origen", "url", "fecha_extraccion",
]
