"""Cliente HTTP «educado»: todas las peticiones a la web pasan por aquí.

Así el uso responsable del scraping queda garantizado en un único sitio:"""

import logging
import random
import time
from urllib.robotparser import RobotFileParser

import requests

import config

log = logging.getLogger(__name__)

# Respuestas ante las que merece la pena esperar y volver a intentarlo.
CODIGOS_REINTENTABLES = {429, 500, 502, 503, 504}
# Respuestas de páginas que no existen: no indican ningún problema.
CODIGOS_NO_EXISTE = {404, 410}


class DemasiadosFallos(Exception):
    """Varias descargas seguidas han fallado: mejor parar que insistir."""


class ClienteEducado:
    """Sesión de requests con las buenas prácticas de scraping incorporadas."""

    def __init__(self, retardo=config.RETARDO_SEGUNDOS):
        # Una única sesión reutiliza la conexión: menos carga para el servidor.
        # requests ya pide las respuestas comprimidas (Accept-Encoding: gzip).
        self.sesion = requests.Session()
        self.sesion.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept-Language": "es-ES,es;q=0.9",
        })
        self.retardo = retardo
        self._ultima_peticion = 0.0
        self._ua_registrado = False
        self._fallos_seguidos = 0

        self.robots = self._cargar_robots()
        # Si robots.txt fija un Crawl-delay mayor que el nuestro, manda el suyo.
        crawl_delay = self.robots.crawl_delay(config.USER_AGENT)
        if crawl_delay:
            self.retardo = max(self.retardo, float(crawl_delay))
        log.info("Retardo mínimo entre peticiones: %.1f s "
                 "(Crawl-delay en robots.txt: %s)", self.retardo, crawl_delay)

    # robots.txt

    def _cargar_robots(self):
        """Descarga robots.txt con nuestro User-Agent y lo analiza."""
        url_robots = config.URL_BASE + "/robots.txt"
        robots = RobotFileParser(url_robots)
        self._esperar_turno()
        try:
            respuesta = self.sesion.get(url_robots,
                                        timeout=config.TIMEOUT_SEGUNDOS)
        except requests.RequestException as error:
            log.error("No se pudo descargar robots.txt (%s): por prudencia "
                      "no se rastreará nada", error)
            robots.disallow_all = True
            return robots

        self._registrar_user_agent(respuesta)
        codigo = respuesta.status_code
        if codigo == 200:
            robots.parse(respuesta.text.splitlines())
            log.info("robots.txt leído y analizado: %s", url_robots)
        elif 400 <= codigo < 500 and codigo not in (401, 403):
            robots.allow_all = True  # no hay robots.txt: no hay restricciones
            log.info("La web no tiene robots.txt (código %s)", codigo)
        else:
            robots.disallow_all = True
            log.error("robots.txt devolvió %s: por prudencia no se rastreará "
                      "nada. Respuesta del servidor: %s",
                      codigo, respuesta.text[:200].strip())
        return robots

    def permitido(self, url):
        """True si robots.txt permite a nuestro User-Agent acceder a la URL."""
        return self.robots.can_fetch(config.USER_AGENT, url)

    # Peticiones

    def obtener(self, url):
        """Descarga una URL de forma responsable. Devuelve el HTML o None.

        Lanza DemasiadosFallos si fallan MAX_FALLOS_SEGUIDOS descargas
        seguidas (las páginas que no existen no cuentan como fallo).
        """
        if not self.permitido(url):
            log.warning("robots.txt no permite acceder a %s: se omite", url)
            return None
        html, codigo = self._descargar(url)
        if html is not None or codigo in CODIGOS_NO_EXISTE:
            self._fallos_seguidos = 0
        else:
            self._fallos_seguidos += 1
            if self._fallos_seguidos >= config.MAX_FALLOS_SEGUIDOS:
                raise DemasiadosFallos(
                    f"{self._fallos_seguidos} descargas fallidas seguidas")
        return html

    def _descargar(self, url):
        """Petición con reintentos. Devuelve (html o None, último código HTTP)."""
        codigo = None
        for intento in range(1, config.MAX_REINTENTOS + 1):
            self._esperar_turno()
            try:
                respuesta = self.sesion.get(url,
                                            timeout=config.TIMEOUT_SEGUNDOS)
            except requests.RequestException as error:
                log.warning("Error de conexión (intento %d/%d) en %s: %s",
                            intento, config.MAX_REINTENTOS, url, error)
                time.sleep(5 * intento)
                continue

            self._registrar_user_agent(respuesta)
            codigo = respuesta.status_code
            if codigo == 200:
                return respuesta.text, codigo
            if codigo in CODIGOS_REINTENTABLES:
                espera = self._segundos_hasta_reintento(respuesta, intento)
                log.warning("Respuesta %s (intento %d/%d) en %s: nuevo "
                            "intento dentro de %d s", codigo, intento,
                            config.MAX_REINTENTOS, url, espera)
                time.sleep(espera)
                continue
            if codigo in CODIGOS_NO_EXISTE:
                log.info("La página %s no existe (%s): se omite", url, codigo)
            else:
                log.warning("Respuesta %s en %s: se omite. Respuesta del "
                            "servidor: %s", codigo, url,
                            respuesta.text[:200].strip())
            return None, codigo

        log.error("Se agotaron los reintentos para %s", url)
        return None, codigo

    def _esperar_turno(self):
        """Respeta el retardo mínimo entre peticiones, más un extra al azar."""
        espera = self.retardo + random.uniform(0, self.retardo / 2)
        transcurrido = time.monotonic() - self._ultima_peticion
        if transcurrido < espera:
            time.sleep(espera - transcurrido)
        self._ultima_peticion = time.monotonic()

    def _registrar_user_agent(self, respuesta):
        """Comprobación del User-Agent: se lee de la petición que salió."""
        if not self._ua_registrado:
            log.info("User-Agent enviado realmente: %s",
                     respuesta.request.headers.get("User-Agent"))
            self._ua_registrado = True

    @staticmethod
    def _segundos_hasta_reintento(respuesta, intento):
        """Usa la cabecera Retry-After si existe; si no, 5, 10, 20 s..."""
        retry_after = respuesta.headers.get("Retry-After", "").strip()
        if retry_after.isdigit():
            return int(retry_after)
        return 5 * 2 ** (intento - 1)
