from datetime import datetime, timedelta

from app.models import incidencia_model, zona_model


class IncidenciaController:
    def __init__(self, view, ahora=datetime.now):
        self.view = view
        self._ahora = ahora
        self.filas = []          # las filas cargadas en la tabla (Jarvis las recuerda para 'atiende esa')
        self.view.refrescar_solicitado.connect(self.refrescar)
        self.view.filtros_cambiados.connect(self.cargar)
        self.view.atender_solicitado.connect(self.atender)
        self.refrescar_zonas()
        self.cargar()

    def _zonas(self):
        return [z["Nombre"] for z in zona_model.listar()]

    def refrescar_zonas(self):
        """Las zonas se crean en vivo al agregar una camara: el combo se vuelve a llenar al actualizar y al aplicar
        filtros (no cuando el usuario toca el filtro, para no rehacer el combo mientras lo usa)."""
        self.view.set_zonas(self._zonas())

    def refrescar(self):
        self.refrescar_zonas()
        return self.cargar()

    def _consulta(self):
        """Solo los filtros puestos: sin ninguno, la consulta es la de siempre."""
        filtros = self.view.filtros()
        consulta = {}
        if filtros["zona"]:
            consulta["zona"] = filtros["zona"]
        if filtros["tipo"]:
            consulta["tipo"] = filtros["tipo"]
        if filtros["solo_sin_atender"]:
            consulta["atendida"] = False
        if filtros["minutos"]:
            consulta["desde"] = self._ahora() - timedelta(minutes=filtros["minutos"])
        return consulta

    def cargar(self):
        filas = incidencia_model.listar(**self._consulta())
        self.filas = list(filas)
        self.view.cargar(filas)
        return len(filas)

    def aplicar_filtros(self, zona=None, tipo=None, solo_sin_atender=False, minutos=None, seleccionar=None):
        """Deja los filtros en la vista (sin recargar dos veces), carga y devuelve cuantas filas quedaron; con
        seleccionar='ultima' marca la primera fila, que es la mas reciente."""
        self.refrescar_zonas()
        self.view.set_filtros(zona=zona, tipo=tipo, solo_sin_atender=solo_sin_atender, minutos=minutos)
        filas = self.cargar()
        if seleccionar == "ultima":
            self.view.seleccionar_primera_fila()
        return filas

    def atender(self, id_incidencia):
        incidencia_model.atender(id_incidencia)
        self.cargar()
