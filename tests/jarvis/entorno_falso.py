class EntornoFalso:
    """Entorno de pruebas: registra cada llamada y puede fallar a pedido."""

    def __init__(self, zonas=("Ingreso", "Patio", "Estacionamiento", "Pasillo"), falla=None):
        self.zonas = list(zonas)
        self.llamadas = []
        self.falla = falla  # nombre del metodo que debe lanzar RuntimeError
        self.atendibles = []                                  # filas que devuelve incidencias_atendibles
        self.lecturas = []                                    # lecturas del entorno (no son acciones)
        self.respuesta_verificar = ("La evidencia está íntegra", False)
        self.pendientes = []                                  # filas que devuelve incidencias_pendientes
        self.camaras = {}                                     # lo que devuelve estado_de_camaras
        self.hay_turno = None                                 # None = no se sabe; True/False = lo que dice turno_abierto
        self.rechazo_telegram = None                          # str: enviar_evidencia_telegram se RECHAZA al confirmar
        self.telegram_ok = True                               # lo que dice telegram_listo
        self.evidencia_telegram = {"id": 12, "zona": "Patio", "tipo": "Sabotaje", "fecha": "2026-11-28 11:20",
                                   "sensible": False}         # dict, o str con el motivo de no poder enviarla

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

    def funcion_camara(self, zona, funcion):
        self._registrar("funcion_camara", zona, funcion)
        return f"{funcion} en {zona}"

    def preset(self, zona, numero, modo):
        self._registrar("preset", zona, numero, modo)
        return f"preset {numero} ({modo}) en {zona}"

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

    def reconectar(self, zona):
        self._registrar("reconectar", zona)
        return f"Reconexión solicitada para {zona}"

    def confirmar_fatiga(self):
        self._registrar("confirmar_fatiga")
        return "Gracias, confirmado."

    def estado_camaras(self, zona=None):
        self._registrar("estado_camaras", *((zona,) if zona else ()))
        return "Todas las cámaras están conectadas."

    def estado_turno(self):
        self._registrar("estado_turno")
        return "Llevas 5 min de turno."

    def abrir_pantalla(self, pantalla, filtros):
        self._registrar("abrir_pantalla", pantalla, filtros)
        return f"Abriendo {pantalla}"

    def turno_abierto(self):
        self.lecturas.append(("turno_abierto",))
        return self.hay_turno

    def abrir_turno(self):
        self._registrar("abrir_turno")
        return "Turno abierto."

    def cerrar_turno(self):
        self._registrar("cerrar_turno")
        return "Turno cerrado."

    def verificar_evidencia(self, numero):
        self._registrar("verificar_evidencia", numero)
        return self.respuesta_verificar

    def incidencias_atendibles(self, filtros):
        self.lecturas.append(("incidencias_atendibles", filtros))
        filas = list(self.atendibles)
        if "ids" in filtros:
            filas = [f for f in filas if f["IdIncidencia"] in filtros["ids"]]
        return filas

    def atender_incidencias(self, ids):
        self._registrar("atender", list(ids))
        return f"Atendí {len(ids)} incidencias."

    def zonas_con_camara(self):
        return list(self.zonas)

    def incidencias_pendientes(self):
        self.lecturas.append(("incidencias_pendientes",))
        return list(self.pendientes)

    def estado_de_camaras(self):
        self.lecturas.append(("estado_de_camaras",))
        return dict(self.camaras)

    def silenciar(self, silenciado):
        self._registrar("silenciar", silenciado)
        return "Voz silenciada." if silenciado else "Voz activada."

    def telegram_listo(self):
        self.lecturas.append(("telegram_listo",))
        return self.telegram_ok

    def evidencia_para_telegram(self, zona, numero):
        self.lecturas.append(("evidencia_para_telegram", zona, numero))
        return self.evidencia_telegram

    def enviar_prueba_telegram(self):
        self._registrar("enviar_prueba_telegram")
        return "Enviando la prueba a Telegram…"

    def enviar_evidencia_telegram(self, id_evidencia):
        if self.rechazo_telegram:
            from app.jarvis.acciones import Rechazo
            raise Rechazo(self.rechazo_telegram)
        self._registrar("enviar_evidencia_telegram", id_evidencia)
        return f"Enviando la evidencia {id_evidencia} a Telegram…"

    def generar_reporte(self, minutos):
        self._registrar("generar_reporte", minutos)
        return "Reporte guardado: reportes\\reporte_20261128_120000.pdf"

    def iniciar_ronda(self):
        self._registrar("iniciar_ronda")
        return "Ronda iniciada."

    def detener_ronda(self):
        self._registrar("detener_ronda")
        return "Ronda detenida."
