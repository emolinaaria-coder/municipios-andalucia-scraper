# Municipios de Andalucía: fichas de Wikipedia

Práctica 1 de **M2.851 Tipología y ciclo de vida de los datos**, Máster Universitario en Ciencia de Datos (UOC).

**Autor:** Eduardo Molina Arias. Práctica realizada de forma individual.

## Descripción

Scraper en Python que navega por las categorías de [Wikipedia en español](https://es.wikipedia.org) a partir de [Categoría:Municipios de Andalucía](https://es.wikipedia.org/wiki/Categor%C3%ADa:Municipios_de_Andaluc%C3%ADa). Descubre los artículos de los municipios andaluces y extrae los datos de su ficha (infobox): provincia, comarca, partido judicial, superficie, altitud, población y su año de referencia, densidad, gentilicio, código postal y coordenadas. El resultado es un CSV con una fila por municipio.

El proceso tiene dos fases:

1. **Descubrimiento de enlaces.** Navega de forma autónoma por el árbol de categorías: la categoría de la comunidad, la subcategoría de cada provincia y otras subcategorías de municipios, como «Municipios costeros de la provincia de Málaga». En cada una recoge dos tipos de enlaces:
   - los artículos de municipios que aparecen directamente en la categoría;
   - las subcategorías propias de muchos municipios (por ejemplo, `Categoría:Bailén`), cuyo artículo tiene el mismo título.

   Se ignoran los anexos y las subcategorías temáticas o de municipios que ya no existen, como «Personas de la provincia de Jaén por localidad» o «Municipios desaparecidos de la provincia de Jaén».
2. **Extracción.** Descarga cada artículo candidato, lee su ficha y guarda la fila en el CSV en cuanto la obtiene.
   - Se descartan las páginas que no tienen ficha de municipio con provincia.
   - Si la página no es la ficha de un municipio, prueba con «Nombre (Provincia)» y con «Nombre (España)». Así distingue Wikipedia los municipios cuyo nombre coincide con otra página: «Linares» es una página de desambiguación y el municipio es «Linares (Jaén)».
   - Como último recurso, busca en la categoría del municipio el artículo de título más parecido, para cuando la categoría y el artículo no se llaman igual («Santa Bárbara de la Casa» frente a «Santa Bárbara de Casa»).
   - Un mismo artículo al que se llega por dos URLs (redirecciones) no se guarda dos veces, porque se usa la URL canónica de la página.

Al terminar muestra un resumen con los municipios por provincia y las celdas rellenas de cada columna.

Se usan `requests` para las peticiones HTTP y `BeautifulSoup` para analizar el HTML. No se usa ninguna API.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `README.md` | Este fichero |
| `requirements.txt` | Librerías necesarias con sus versiones (generado con `pip freeze`) |
| `source/main.py` | Punto de entrada: lee los parámetros y ejecuta las dos fases |
| `source/config.py` | Configuración: URL, categoría inicial, User-Agent, pausas y columnas del CSV |
| `source/cliente_http.py` | Cliente HTTP responsable: robots.txt, User-Agent, pausas y reintentos |
| `source/rastreador.py` | Fase 1: navegación por categorías y descubrimiento de enlaces |
| `source/extractor.py` | Fase 2: extracción de los datos de la ficha de cada municipio |
| `source/almacen.py` | Guardado incremental del CSV, con reanudación si se interrumpe |
| `dataset/municipios_andalucia.csv` | Dataset generado |

## Instalación

Requiere Python 3.8 o superior.

```bash
git clone https://github.com/emolinaaria-coder/municipios-andalucia-scraper.git
cd municipios-andalucia-scraper
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Windows (PowerShell)
source .venv/bin/activate         # Linux / macOS
pip install -r requirements.txt
```

Antes de lanzarlo, pon un correo o una URL de contacto en `CONTACTO`, dentro de `source/config.py`. La [política de User-Agent de Wikimedia](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) pide que los scripts se identifiquen con un User-Agent informativo que incluya una forma de contacto.

## Uso

Desde la raíz del repositorio y con el entorno virtual activado:

```bash
python source/main.py [opciones]
```

| Parámetro | Por defecto | Descripción |
|---|---|---|
| `--categoria` | `Municipios de Andalucía` | Categoría de partida, sin el prefijo `Categoría:` |
| `--salida` | `dataset/municipios_andalucia.csv` | Ruta del CSV de salida |
| `--max-municipios` | `0` (todos) | Número máximo de municipios candidatos que se descargan |
| `--retardo` | `1.0` | Segundos mínimos entre peticiones; se añade hasta un 50 % al azar |
| `--profundidad` | `2` | Niveles de subcategorías de municipios que se exploran |
| `--sobrescribir` | desactivado | Empieza el CSV de cero en lugar de continuar el existente |

### Ejemplos

```bash
# Dataset completo: los municipios de Andalucía en unos 20 minutos
python source/main.py

# Prueba rápida: 5 municipios de la provincia de Jaén en un CSV aparte
python source/main.py --categoria "Municipios de la provincia de Jaén" --max-municipios 5 --salida dataset/prueba.csv --sobrescribir

# Una sola provincia: los 97 municipios de Jaén en unos 3 minutos
python source/main.py --categoria "Municipios de la provincia de Jaén" --salida dataset/jaen.csv

# Ayuda con todos los parámetros
python source/main.py --help
```

Si la ejecución se interrumpe (Ctrl+C, un corte de red...), basta con relanzar el mismo comando: continúa donde lo dejó. Las filas se guardan una a una y los municipios que ya están en el CSV no se vuelven a descargar. El progreso se muestra por pantalla y se guarda también en `scraper.log`.

## Dataset

Publicado en Zenodo con DOI: [10.5281/zenodo.23952971](https://doi.org/10.5281/zenodo.23952971)

El CSV está en UTF-8, separado por comas, con una fila por municipio. Los valores se guardan tal como aparecen en la ficha, con sus unidades y separadores de miles, sin limpiar. Solo las coordenadas y el año de la población se convierten a números. Cuando una celda tiene varios valores (varios gentilicios o códigos postales), se separan con «; ». Si un artículo no incluye un dato, la celda queda vacía.

| Columna | Descripción |
|---|---|
| `nombre` | Nombre del municipio (título del artículo) |
| `comunidad_autonoma` | Comunidad autónoma |
| `provincia` | Provincia |
| `comarca` | Comarca |
| `partido_judicial` | Partido judicial |
| `superficie` | Superficie del término municipal, con unidad (km²) |
| `altitud` | Altitud, con unidad (m) |
| `poblacion` | Población total, con unidad (hab.) |
| `anio_poblacion` | Año al que se refiere la cifra de población |
| `densidad` | Densidad de población, con unidad (hab./km²) |
| `gentilicio` | Gentilicio |
| `codigo_postal` | Código postal o códigos postales |
| `latitud`, `longitud` | Coordenadas en grados decimales |
| `categoria_origen` | Categoría de Wikipedia en la que se encontró el artículo |
| `url` | URL del artículo (identifica cada fila) |
| `fecha_extraccion` | Fecha y hora de la descarga en UTC (ISO 8601) |

## Uso responsable

- **robots.txt.** Se descarga al empezar y se consulta antes de cada petición. Cualquier URL no permitida (por ejemplo, las de `/w/`) se omite.
- **Solo páginas `/wiki/...` sin parámetros.** Es lo que recomienda la [Robot policy de Wikimedia](https://wikitech.wikimedia.org/wiki/Robot_policy) para rastrear el sitio web.
- **User-Agent propio** con nombre, versión, contacto y librería, según la política de User-Agent. El valor enviado se registra en el log.
- **Peticiones de una en una**, nunca en paralelo, con al menos 1 segundo entre ellas más un margen aleatorio. En total son unas 800 peticiones.
- **Reintentos con espera creciente** ante errores 429 y 5xx, respetando la cabecera `Retry-After`. El proceso se detiene si fallan 5 descargas seguidas.
- **Minimización de datos.** No se recoge ningún dato personal. Por ejemplo, el nombre del alcalde o su partido se descartan aunque estén en la ficha.

## Licencias

- **Dataset:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.es), la misma licencia que el texto de Wikipedia del que procede.
- **Librerías utilizadas:**

| Librería | Licencia |
|---|---|
| requests | Apache-2.0 |
| beautifulsoup4 | MIT |
| soupsieve | MIT |
| certifi | MPL-2.0 |
| charset-normalizer | MIT |
| idna | BSD-3-Clause |
| urllib3 | MIT |
| typing_extensions | PSF-2.0 |
