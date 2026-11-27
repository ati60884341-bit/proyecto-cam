import traceback
from datetime import datetime

from app.models import turno_model


class TurnoController:
    def __init__(self, view, usuario, al_cerrar_turno=None):
        self.view = view
        self.usuario = usuario
        self.al_cerrar_turno = al_cerrar_turno
        self.id_turno_actual = None
        self.fecha_inicio_actual = None

        self.view.abrir_turno_solicitado.connect(self.abrir)
        self.view.cerrar_turno_solicitado.connect(self.cerrar)
        self.view.refrescar_solicitado.connect(self.cargar_historial)

        abierto = turno_model.turno_abierto(usuario["IdUsuario"])
        if abierto:
            self.id_turno_actual = abierto["IdTurno"]
            self.fecha_inicio_actual = abierto["FechaInicio"]
        self.view.set_turno_abierto(abierto is not None)
        self.cargar_historial()

    def abrir(self):
        self.id_turno_actual = turno_model.abrir(self.usuario["IdUsuario"])
        abierto = turno_model.turno_abierto(self.usuario["IdUsuario"])
        self.fecha_inicio_actual = abierto["FechaInicio"] if abierto else datetime.now()
        self.view.set_turno_abierto(True)

    def cerrar(self):
        inicio = self.fecha_inicio_actual
        habia_turno = self.id_turno_actual is not None
        if self.id_turno_actual:
            turno_model.cerrar(self.id_turno_actual)
            self.id_turno_actual = None
            self.fecha_inicio_actual = None
        self.view.set_turno_abierto(False)
        self.cargar_historial()
        if habia_turno and self.al_cerrar_turno:
            # cerrar() corre dentro de un slot Qt: una excepcion no atrapada
            # aqui abortaria el proceso, y el cierre ya quedo hecho arriba
            try:
                self.al_cerrar_turno(inicio, datetime.now())
            except Exception:
                traceback.print_exc()

    def cargar_historial(self):
        self.view.cargar_historial(turno_model.listar_historial())
