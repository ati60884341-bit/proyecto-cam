"""Hilos del cuidado local de la instalacion (Fase 2A del radar): buscar la nueva IP de una camara."""
from PySide6.QtCore import QThread, Signal

from app.deteccion import actualizacion, auditoria, salud


class BusquedaIpThread(QThread):
    """Busca por MAC la IP actual de una camara que dejo de responder. Solo redes privadas; cancelable."""

    encontrada = Signal(str, str)           # (zona, ip nueva)

    def __init__(self, zona, mac, rango, ip_actual=None, buscar=None, parent=None):
        super().__init__(parent)
        self.zona, self.mac, self.rango, self.ip_actual = zona, mac, rango, ip_actual
        self._buscar = buscar
        self._cancelado = False

    def cancelar(self):
        self._cancelado = True

    def run(self):
        buscar = self._buscar or salud.buscar_ip_por_mac
        try:
            ip = buscar(self.mac, self.rango, cancelar=lambda: self._cancelado, ip_actual=self.ip_actual)
        except Exception:
            return                          # sin red o rango no permitido: no hay nada que reconectar
        if ip:
            self.encontrada.emit(self.zona, ip)


class RevisionThread(QThread):
    """Revisa un equipo del radar: la hora (solo con usuario y clave) y la auditoria pasiva (siempre, sin clave). Borra la
    clave al terminar. `hallazgos` es None si la auditoria no pudo hacerse."""

    resultado = Signal(dict)       # {"ip", "hora": dict|None, "mensaje_hora": str|None, "hallazgos": list|None}

    def __init__(self, ip, puerto_onvif, usuario, clave, revisar_hora=None, auditar=None, parent=None):
        super().__init__(parent)
        self.ip, self.puerto, self.usuario, self.clave = ip, puerto_onvif, usuario, clave
        self._revisar_hora, self._auditar = revisar_hora, auditar

    def run(self):
        revisar_hora = self._revisar_hora or salud.revisar_hora_camara
        auditar = self._auditar or auditoria.auditar
        hora = mensaje = hallazgos = None
        try:
            if self.usuario and self.clave:
                try:
                    hora = revisar_hora(self.ip, self.puerto, self.usuario, self.clave)
                except salud.ErrorHora as error:
                    mensaje = str(error)
            else:
                mensaje = "Falta usuario y clave para leer la hora."
            try:
                hallazgos = [h.a_dict() for h in auditar(self.ip, self.puerto)]
            except Exception:
                hallazgos = None
            self.resultado.emit({"ip": self.ip, "hora": hora, "mensaje_hora": mensaje, "hallazgos": hallazgos})
        finally:
            self.clave = ""


class CorregirHoraThread(QThread):
    """Fija la hora de la camara con la de internet (solo a pedido del Administrador). Borra la clave al terminar."""

    corregida = Signal(dict)       # el estado de la hora ya corregido, con su "ip"
    fallo = Signal(str)

    def __init__(self, ip, puerto_onvif, usuario, clave, corregir=None, parent=None):
        super().__init__(parent)
        self.ip, self.puerto, self.usuario, self.clave = ip, puerto_onvif, usuario, clave
        self._corregir = corregir

    def run(self):
        corregir = self._corregir or salud.corregir_hora_camara
        try:
            self.corregida.emit(dict(corregir(self.ip, self.puerto, self.usuario, self.clave), ip=self.ip))
        except salud.ErrorHora as error:
            self.fallo.emit(str(error))
        except Exception:
            self.fallo.emit("No se pudo corregir la hora.")
        finally:
            self.clave = ""


class ActualizarCatalogoThread(QThread):
    """Consulta el catalogo firmado de huellas (un GET a GitHub, sin datos de la instalacion). Cualquier fallo inesperado se
    informa como «sin internet»: el catalogo vigente no cambia."""

    resultado = Signal(dict)       # {"estado", "version", "mensaje"}

    def __init__(self, actualizar=None, parent=None):
        super().__init__(parent)
        self._actualizar = actualizar

    def run(self):
        try:
            r = (self._actualizar or actualizacion.actualizar_catalogo)()
            self.resultado.emit({"estado": r.estado, "version": r.version, "mensaje": r.mensaje})
        except Exception:
            self.resultado.emit({"estado": "sin_internet", "version": 0,
                                 "mensaje": "No se pudo consultar el catálogo; se usa el guardado."})
