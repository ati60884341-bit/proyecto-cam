"""Deteccion automatica de camaras/grabadores en la red local ("radar de
camaras"): es el mismo mecanismo que usan las herramientas propias de cada
fabricante (SADP de Hikvision, ConfigTool de Dahua, etc.) para "buscar"
dispositivos sin que el usuario tenga que saber su IP de antemano.

Dos metodos, usados en orden:
1. WS-Discovery (estandar ONVIF): una sonda multicast UDP a la que
   responden los dispositivos con ONVIF habilitado, dando su IP. De ahi se
   consulta ONVIF directo al dispositivo para sacar marca/modelo reales
   (el propio equipo se identifica) y una estimacion de si es una camara
   suelta o un grabador con varios canales.
2. Barrido del puerto 554 (RTSP) en toda la subred: respaldo para equipos
   que no respondieron al WS-Discovery (ONVIF apagado, o firmware que no
   lo implementa bien - pasa seguido con equipos economicos). Estos quedan
   con marca/modelo "Desconocidos" salvo que un reintento de ONVIF directo
   contra esa IP si funcione.

Honestidad: esto es deteccion "de buena fe", no infalible. La cantidad de
canales (VideoSources de ONVIF) es una buena pista de si es un grabador,
pero no una garantia en todas las marcas/firmwares; el usuario confirma o
corrige al agregar el equipo desde las pestanas "Camaras" o "NVR / DVR".
"""

import ipaddress
import socket
import time
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

from PySide6.QtCore import QThread, Signal

GRUPO_WS_DISCOVERY = "239.255.255.250"
PUERTO_WS_DISCOVERY = 3702
TIEMPO_ESCUCHA_WS_DISCOVERY_SEG = 4.0

# puertos ONVIF conocidos por marca/modelo: 2020 es el que usa TP-Link Tapo
# (no el 80 "estandar" de la mayoria del resto); se prueban todos en orden
PUERTOS_ONVIF_COMUNES = (80, 8080, 2020, 8899, 8000)

_PROBE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
            xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
            xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
            xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:{msgid}</w:MessageID>
    <w:To e:mustUnderstand="1">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action e:mustUnderstand="1">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>"""


def _extraer_ip_de_probematch(datos_xml):
    """Saca el host del primer XAddr de una respuesta ProbeMatch. Si el XML
    no se puede interpretar (pasa con firmware que no sigue bien el
    estandar), se devuelve None y el llamador usa la IP de origen del
    paquete UDP como respaldo."""
    try:
        texto = datos_xml.decode("utf-8", errors="ignore")
        raiz = ET.fromstring(texto)
        for elem in raiz.iter():
            if elem.tag.endswith("XAddrs") and elem.text:
                primera_url = elem.text.strip().split()[0]
                return urlparse(primera_url).hostname
    except Exception:
        pass
    return None


def enviar_probe_ws_discovery(tiempo_escucha=TIEMPO_ESCUCHA_WS_DISCOVERY_SEG):
    """Manda la sonda WS-Discovery estandar de ONVIF por multicast UDP y
    escucha las respuestas (ProbeMatch) durante tiempo_escucha segundos.
    Devuelve un set de IPs distintas que respondieron."""
    mensaje = _PROBE_XML.format(msgid=uuid.uuid4()).encode("utf-8")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)
    except OSError:
        pass

    ips = set()
    try:
        sock.sendto(mensaje, (GRUPO_WS_DISCOVERY, PUERTO_WS_DISCOVERY))
        fin = time.time() + tiempo_escucha
        while True:
            restante = fin - time.time()
            if restante <= 0:
                break
            sock.settimeout(restante)
            try:
                datos, direccion = sock.recvfrom(65535)
            except socket.timeout:
                break
            except OSError:
                break
            ip_respuesta = _extraer_ip_de_probematch(datos) or direccion[0]
            if ip_respuesta:
                ips.add(ip_respuesta)
    except OSError:
        pass  # sin red, o multicast bloqueado: se devuelve lo que se tenga (nada)
    finally:
        sock.close()
    return ips


# palabras clave para reconocer el texto LIBRE que cada fabricante pone en
# su propio campo ONVIF "Manufacturer" (ej. "Hangzhou Hikvision Digital
# Technology Co.,Ltd.", "TP-LINK") y llevarlo a la marca que usan los
# desplegables de "Camaras"/"NVR-DVR" en esta app
_PALABRAS_CLAVE_MARCA = {
    "hikvision": "Hikvision",
    "dahua": "Dahua",
    "tp-link": "Tapo",
    "tplink": "Tapo",
    "tapo": "Tapo",
}


def normalizar_marca(fabricante_onvif):
    """"Hangzhou Hikvision Digital Technology Co.,Ltd." -> "Hikvision"
    (la marca tal como aparece en los desplegables de la app). "Generico"
    si no se reconoce ninguna palabra clave - el usuario la ajusta a mano."""
    texto = (fabricante_onvif or "").lower()
    for clave, marca_app in _PALABRAS_CLAVE_MARCA.items():
        if clave in texto:
            return marca_app
    return "Generico"


def consultar_onvif(ip, usuario="admin", clave="", puertos=PUERTOS_ONVIF_COMUNES, timeout=2.5):
    """Prueba los puertos ONVIF mas comunes contra una IP. Si alguno
    responde, devuelve un dict con marca/modelo REALES (el dispositivo se
    identifica solo via GetDeviceInformation) y una estimacion de si es
    una camara suelta o un grabador, contando sus fuentes de video
    (GetVideoSources: una por canal fisico). None si ninguno respondio."""
    try:
        from onvif import ONVIFCamera
    except ImportError:
        return None

    for puerto in puertos:
        try:
            camara = ONVIFCamera(ip, puerto, usuario, clave)
            dispositivo = camara.create_devicemgmt_service()
            info = dispositivo.GetDeviceInformation()
        except Exception:
            continue

        canales = 1
        try:
            media = camara.create_media_service()
            fuentes = media.GetVideoSources()
            if fuentes:
                canales = len(fuentes)
        except Exception:
            pass  # algunos firmwares no exponen GetVideoSources: se asume 1

        marca_cruda = getattr(info, "Manufacturer", None) or "Desconocida"
        return {
            "ip": ip,
            "puerto_onvif": puerto,
            "marca": marca_cruda,
            "marca_app": normalizar_marca(marca_cruda),
            "modelo": getattr(info, "Model", None) or "Desconocido",
            "firmware": getattr(info, "FirmwareVersion", None) or "",
            "numero_serie": getattr(info, "SerialNumber", None) or "",
            "canales_detectados": canales,
            "tipo_estimado": "Grabador DVR/NVR" if canales > 1 else "Camara individual",
            "metodo": "ONVIF",
        }
    return None


def red_local_cidr():
    """Subred /24 de esta PC (ej. 192.168.1.0/24) para el barrido de
    respaldo, sin que el usuario tenga que escribir nada. No abre ninguna
    conexion de verdad (UDP "connect" solo elige la interfaz de salida)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip_local = s.getsockname()[0]
    except OSError:
        ip_local = "127.0.0.1"
    finally:
        s.close()
    partes = ip_local.split(".")
    return f"{'.'.join(partes[:3])}.0/24"


def escanear_puerto_554(red_cidr, timeout=0.3, hilos=60):
    """Barrido del puerto RTSP (554) en toda la subred: encuentra equipos
    que transmiten video pero no respondieron al WS-Discovery. Concurrente
    (ThreadPoolExecutor) para que revisar 254 direcciones tome segundos, no
    minutos."""
    red = ipaddress.ip_network(red_cidr, strict=False)
    encontrados = []

    def probar(ip):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect((str(ip), 554))
            return str(ip)
        except OSError:
            return None
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=hilos) as pool:
        futuros = [pool.submit(probar, ip) for ip in red.hosts()]
        for futuro in as_completed(futuros):
            resultado = futuro.result()
            if resultado:
                encontrados.append(resultado)
    return encontrados


class RadarEscaneoThread(QThread):
    """Corre el motor de deteccion por capas (WS-Discovery, MAC, puertos, banners y reglas del catalogo; ver
    `app/deteccion`) sobre la red de esta PC y emite cada hallazgo para que las tarjetas del Radar se llenen en vivo.
    Con usuario y clave escritos (nunca se prueban claves por defecto), tambien le pide su perfil ONVIF a cada equipo que
    lo exige (marca, modelo, canales, si gira). Se puede cancelar."""

    progreso = Signal(str)
    dispositivo_encontrado = Signal(dict)
    terminado = Signal(int)  # total de dispositivos encontrados

    def __init__(self, escaneo_completo=False, usuario="admin", clave="", parent=None, escanear=None, perfilar=None,
                 rango=None):
        super().__init__(parent)
        self.escaneo_completo = escaneo_completo       # el motor siempre revisa toda la red: se conserva por compatibilidad
        self.usuario = usuario
        self.clave = clave
        self._escanear = escanear
        self._perfilar = perfilar
        self._rango = rango
        self._total = 0
        self.cancelado = False

    def cancelar(self):
        self.cancelado = True

    def _emitir(self, info):
        self._total += 1
        self.dispositivo_encontrado.emit(info)

    def run(self):
        from app.deteccion import escaneo, perfil_onvif
        from app.deteccion.adaptador import info_desde_dispositivo, info_desde_perfil
        from app.deteccion.actualizacion import cargar_catalogo
        from app.deteccion.red import RangoNoPermitido

        escanear = self._escanear or escaneo.escanear
        perfilar = self._perfilar or perfil_onvif.perfilar
        rango = self._rango or red_local_cidr()
        self.progreso.emit(f"Buscando equipos de video en {rango} (WS-Discovery, puertos y banners)...")
        try:
            dispositivos = escanear(rango, cargar_catalogo(), progreso=self._avance, cancelar=lambda: self.cancelado)
        except RangoNoPermitido as error:
            self.progreso.emit(f"No se puede escanear: {error}")
            self.terminado.emit(0)
            return
        except Exception as error:
            self.progreso.emit(f"El escaneo fallo ({type(error).__name__}).")        # nunca el texto: podria traer datos
            self.terminado.emit(0)
            return
        for d in dispositivos:
            info = info_desde_dispositivo(d.a_dict())
            if self.clave and not self.cancelado and info["acceso"] != "sin_onvif":
                self.progreso.emit(f"Leyendo {info['ip']} con el usuario y la clave indicados...")
                try:
                    info = info_desde_perfil(info, perfilar(info["ip"], info["puerto_onvif"] or 80, self.usuario, self.clave))
                except Exception:
                    pass                                  # sin acceso: queda como lo vio el escaneo (con su motivo)
            self._emitir(info)
        self.progreso.emit(
            f"Escaneo terminado: {self._total} dispositivo(s) encontrado(s)." if self._total
            else "Escaneo terminado: no se encontro ningun dispositivo."
        )
        self.terminado.emit(self._total)
        self.clave = ""

    def _avance(self, hecho, total):
        if total and hecho % max(1, total // 10) == 0:
            self.progreso.emit(f"Revisando la red... {int(100 * hecho / total)}%")


class ReintentoCredencialesThread(QThread):
    """Lee el perfil ONVIF de UNA sola IP con el usuario y la clave dados (sin repetir el escaneo): para cuando una
    ficha quedo sin marca o modelo porque el equipo exige autenticacion. Nunca prueba otras claves."""

    resultado = Signal(dict)
    fallo = Signal(str)

    def __init__(self, ip, usuario="admin", clave="", info_base=None, parent=None, perfilar=None):
        super().__init__(parent)
        self.ip = ip
        self.usuario = usuario
        self.clave = clave
        self.info_base = info_base or {"ip": ip, "marca": "Desconocida", "categoria": "desconocida", "modelo": "Desconocido",
                                       "puerto_onvif": None, "canales_detectados": 1}
        self._perfilar = perfilar

    def run(self):
        from app.deteccion import perfil_onvif
        from app.deteccion.adaptador import info_desde_perfil

        perfilar = self._perfilar or perfil_onvif.perfilar
        puertos = [p for p in dict.fromkeys([self.info_base.get("puerto_onvif"), *PUERTOS_ONVIF_COMUNES]) if p]
        mensaje = "Ese equipo no respondio ONVIF."
        try:
            for puerto in puertos:
                try:
                    perfil = perfilar(self.ip, puerto, self.usuario, self.clave)
                except perfil_onvif.ErrorAutenticacion:
                    mensaje = "Usuario o clave incorrectos."
                    break
                except perfil_onvif.ErrorSinOnvif:
                    continue
                except perfil_onvif.ErrorPerfil:
                    mensaje = "No se pudo leer el perfil (ErrorPerfil)."      # un puerto cerrado puede llegar asi (Windows en espanol)
                    continue
                except Exception as error:
                    mensaje = f"No se pudo leer el perfil ({type(error).__name__})."
                    break
                info = info_desde_perfil(dict(self.info_base, puerto_onvif=puerto), perfil)
                self.resultado.emit(info)
                return
            self.fallo.emit(mensaje)
        finally:
            self.clave = ""
