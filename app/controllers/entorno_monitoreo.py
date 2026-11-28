"""Adaptador entre Jarvis y el programa (spec 5.2: el ejecutor llama a los controladores existentes, nunca a los
modelos, para heredar sus reglas). Implementa el protocolo `Entorno` del nucleo; cada metodo devuelve el texto
del resultado. No decide nada: solo traduce."""


class EntornoMonitoreo:
    def __init__(self, controlador, ir_a_dashboard=lambda: None):
        self._c = controlador
        self._ir_a_dashboard = ir_a_dashboard

    def zoom(self, zona, accion):
        return self._c._ajustar_zoom(zona, accion)

    def mover(self, zona, direccion):
        return self._c._mover_camara(zona, direccion)

    def ampliar(self, zona):
        self._c.ampliar_zona(zona)
        return f"Ampliando {zona}"

    def vista_general(self):
        """Volver al dashboard y cerrar las ventanas ampliadas; no toca el zoom de las camaras."""
        self._c.cerrar_ventanas_ampliadas()
        self._ir_a_dashboard()
        return "Mostrando la vista general"

    def capturar(self, zona):
        if self._c.capturar_evidencia(zona):
            return f"Evidencia capturada en {zona}"
        return f"No pude capturar: no hay imagen en {zona}"

    def amenaza(self, activar):
        if self._c.deteccion_amenaza_activa == bool(activar):
            return "La detección de amenazas ya estaba activa" if activar else "La detección de amenazas ya estaba apagada"
        self._c.establecer_deteccion_amenaza(activar)
        return "Detección de amenazas activada" if activar else "Detección de amenazas apagada"

    def zonas_con_camara(self):
        return list(self._c.hilos_camara)
