class EntornoFalso:
    """Entorno de pruebas: registra cada llamada y puede fallar a pedido."""

    def __init__(self, zonas=("Ingreso", "Patio", "Estacionamiento", "Pasillo"), falla=None):
        self.zonas = list(zonas)
        self.llamadas = []
        self.falla = falla  # nombre del metodo que debe lanzar RuntimeError

    def _registrar(self, nombre, *args):
        if self.falla == nombre:
            raise RuntimeError(f"fallo simulado en {nombre}")
        self.llamadas.append((nombre, *args))

    def zoom(self, zona, accion):
        self._registrar("zoom", zona, accion)
        return f"{accion} en {zona}"

    def mover(self, zona, direccion):
        self._registrar("mover", zona, direccion)
        return f"Moviendo {zona} hacia {direccion}"

    def ampliar(self, zona):
        self._registrar("ampliar", zona)
        return f"Ampliando {zona}"

    def vista_general(self):
        self._registrar("vista_general")
        return "Mostrando vista general"

    def capturar(self, zona):
        self._registrar("capturar", zona)
        return f"Evidencia capturada en {zona}"

    def amenaza(self, activar):
        self._registrar("amenaza", activar)
        return "Detección de amenazas activada" if activar else "Detección de amenazas apagada"

    def zonas_con_camara(self):
        return list(self.zonas)
