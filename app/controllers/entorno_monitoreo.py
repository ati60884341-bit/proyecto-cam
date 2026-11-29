"""Adaptador entre Jarvis y el programa (spec 5.2: el ejecutor llama a los controladores existentes, nunca a los
modelos, para heredar sus reglas). Implementa el protocolo `Entorno` del nucleo; cada metodo devuelve el texto
del resultado. No decide nada: solo traduce. Unica excepcion: la verificacion de una evidencia y la lista de
incidencias atendibles LEEN de los modelos (sin efectos), y atender_varias escribe con el seguro del modelo."""
import os
import threading
import traceback
from datetime import datetime, timedelta

from app.jarvis.acciones import LIMITE_ATENDER, MENSAJE_NADA_QUE_ATENDER, Rechazo
from app.config import BASE_DIR
from app.jarvis.ronda import SEGUNDOS_POR_RONDA
from app.models import evidencia_model, incidencia_model
from app.services import hash_service, registro_camaras_service, reporte_service, telegram_service
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_sensibilidad import es_sensible

_NO_ATENDIBLES = ("Panico", "Amenaza")
LIMITE_PARA_IDS = 500            # al buscar incidencias NOMBRADAS (por id) se mira mas atras que el tope de atender


class EntornoMonitoreo:
    def __init__(self, controlador, ir_a_dashboard=lambda: None, navegador=None, turnos=None, ahora=datetime.now):
        self._c = controlador
        self._ir_a_dashboard = ir_a_dashboard
        self._navegador = navegador
        self._turnos = turnos
        self._ahora = ahora

    # ---------------- camaras ----------------
    def zoom(self, zona, accion):
        return self._c._ajustar_zoom(zona, accion)

    def _puede_moverse(self, zona):
        """True/False segun lo que se sabe de la camara (capacidades leidas con sus credenciales, o su categoria); None si no
        se sabe (camara anterior al radar): entonces se intenta como siempre."""
        camara = self._c.camaras_por_zona.get(zona)
        if not camara:
            return None
        capacidades = registro_camaras_service.capacidades_de(camara)
        if capacidades is not None:
            return capacidades.ptz
        if camara.get("Categoria") in ("fija", "canal_dvr"):
            return False
        return True if camara.get("Categoria") == "ptz" else None

    def mover(self, zona, direccion):
        if self._puede_moverse(zona) is False:
            return f"La cámara de {zona} no se mueve (es fija)."
        return self._c._mover_camara(zona, direccion)

    def funcion_camara(self, zona, funcion):
        """Sirena, luz, privacidad, seguimiento, vision nocturna...: van por la nube Imou (ver imou_cloud.py)."""
        return self._c._accion_nube_imou(zona, funcion)

    def preset(self, zona, numero, modo):
        if self._puede_moverse(zona) is False:
            return f"La cámara de {zona} no se mueve (es fija): no tiene posiciones guardadas."
        return self._c._usar_preset_camara(zona, int(numero), modo)

    def ampliar(self, zona):
        self._c.detener_ronda()                     # lo que el usuario pide manda sobre la ronda
        self._c.ampliar_zona(zona)
        return f"Ampliando {zona}"

    def vista_general(self):
        """Volver al dashboard y cerrar las ventanas ampliadas; no toca el zoom de las camaras."""
        self._c.detener_ronda()
        self._c.cerrar_ventanas_ampliadas()
        self._ir_a_dashboard()
        return "Mostrando la vista general"

    def capturar(self, zona):
        if self._c.capturar_evidencia(zona):
            return f"Evidencia capturada en {zona}"
        return f"No pude capturar: no hay imagen en {zona}"

    def reconectar(self, zona):
        if self._c.reconectar_camara(zona):
            return f"Reconexión solicitada para {zona}"
        return f"No hay cámara activa en {zona}"

    def amenaza(self, activar):
        if self._c.deteccion_amenaza_activa == bool(activar):
            return "La detección de amenazas ya estaba activa" if activar else "La detección de amenazas ya estaba apagada"
        self._c.establecer_deteccion_amenaza(activar)
        return "Detección de amenazas activada" if activar else "Detección de amenazas apagada"

    def zonas_con_camara(self):
        return list(self._c.hilos_camara)

    # ---------------- voz ----------------
    def silenciar(self, silenciado):
        self._c.establecer_silencio(bool(silenciado))
        return "Voz silenciada; sigo respondiendo en pantalla." if silenciado else "Voz activada."

    # ---------------- sugerencias (lecturas) ----------------
    def incidencias_pendientes(self):
        """Sin atender del turno abierto, o de las ultimas 8 h sin turno. Es una LECTURA: incluye Panico y Amenaza (las
        reglas de sugerencia los necesitan; la voz nunca los dice)."""
        inicio = getattr(self._turnos, "fecha_inicio_actual", None) if self._turnos is not None else None
        desde = inicio if inicio is not None else self._ahora() - timedelta(hours=8)
        return incidencia_model.listar(atendida=False, desde=desde)

    def estado_de_camaras(self):
        """{zona: conectada|sin_senal|sabotaje} de las zonas con camara activa y estado conocido (una copia)."""
        return {z: e for z, e in self._c.estado_por_zona.items() if z in self._c.hilos_camara}

    # ---------------- estado y fatiga ----------------
    def confirmar_fatiga(self):
        if not self._c.fatiga.solicitud_activa:
            return "No hay ninguna solicitud de atención pendiente."
        self._c._confirmar_fatiga()
        return "Gracias, confirmado."

    def estado_camaras(self, zona=None):
        if zona:
            if zona not in self._c.hilos_camara:
                return f"No hay cámara activa en {zona}."
            return {
                "sin_senal": f"La cámara de {zona} está caída.",
                "sabotaje": f"La cámara de {zona} reportó un posible sabotaje.",
                "conectada": f"La cámara de {zona} está conectada.",
            }.get(self._c.estado_por_zona.get(zona), f"La cámara de {zona} se está conectando.")
        zonas = list(self._c.hilos_camara)
        if not zonas:
            return "No hay cámaras activas."
        estados = self._c.estado_por_zona
        caidas = [z for z in zonas if estados.get(z) == "sin_senal"]
        sabotaje = [z for z in zonas if estados.get(z) == "sabotaje"]
        conectando = [z for z in zonas if z not in estados]
        partes = []
        if caidas:
            partes.append(f"Cámaras caídas: {', '.join(caidas)}.")
        if sabotaje:
            partes.append(f"Posible sabotaje en: {', '.join(sabotaje)}.")
        if conectando:
            partes.append(f"Conectando: {', '.join(conectando)}.")
        return " ".join(partes) or "Todas las cámaras están conectadas."

    def estado_turno(self):
        if self._turnos is None:
            return "No puedo consultar el turno aquí."
        inicio = self._turnos.fecha_inicio_actual
        if inicio is None:
            return "No hay un turno abierto."
        horas, minutos = divmod(max(0, int((self._ahora() - inicio).total_seconds() // 60)), 60)
        return f"Llevas {horas} h {minutos} min de turno." if horas else f"Llevas {minutos} min de turno."

    # ---------------- pantallas ----------------
    def abrir_pantalla(self, pantalla, filtros):
        """(texto, sensible): una pantalla filtrada por Panico o Amenaza se abre, pero la voz solo dice el mensaje
        neutro (spec 6.2: una consulta filtrada por esos tipos es sensible aunque no haya filas)."""
        if self._navegador is None:
            return "No puedo abrir pantallas aquí.", False
        sensible = sin_tildes(str((filtros or {}).get("tipo") or "").lower()) in ("panico", "amenaza")
        texto = self._navegador.abrir(pantalla, filtros)
        if pantalla == "incidencias":
            self._recordar_incidencias_mostradas()
        return texto, sensible

    def _recordar_incidencias_mostradas(self):
        """Lo que la pantalla Incidencias acaba de mostrar es de lo que se habla ('atiende esa'). Nunca rompe abrir."""
        filas = getattr(self._navegador, "filas_incidencias", None)
        if not callable(filas):
            return
        try:
            self._c.jarvis.recordar_incidencias(filas())
        except Exception:
            traceback.print_exc()

    # ---------------- turnos ----------------
    def turno_abierto(self):
        """True/False, o None si no se puede saber (sin controlador de turnos)."""
        if self._turnos is None:
            return None
        return self._turnos.id_turno_actual is not None

    def abrir_turno(self):
        if self._turnos is None:
            return "No puedo abrir turnos aquí."
        if self._turnos.id_turno_actual is not None:
            return "Ya hay un turno abierto."
        self._turnos.abrir()
        return "Turno abierto."

    def cerrar_turno(self):
        if self._turnos is None:
            return "No puedo cerrar turnos aquí."
        if self._turnos.id_turno_actual is None:
            return "No hay un turno abierto."
        self._turnos.cerrar()
        return "Turno cerrado."

    # ---------------- incidencias y evidencias ----------------
    def incidencias_atendibles(self, filtros):
        """Sin atender y NUNCA Panico/Amenaza (se piden asi al modelo y se descartan de nuevo aqui)."""
        # una fila de mas que el tope: basta para saber si son 'mas de 50' sin traer cientos
        ids = filtros.get("ids")
        # con ids se piden mas filas: la incidencia nombrada puede no estar entre las 51 mas recientes
        consulta = {"atendida": False, "excluir_tipos": _NO_ATENDIBLES,
                    "limite": LIMITE_PARA_IDS if ids is not None else LIMITE_ATENDER + 1}
        if filtros.get("zona"):
            consulta["zona"] = filtros["zona"]
        if filtros.get("tipo"):
            consulta["tipo"] = filtros["tipo"]
        if filtros.get("minutos"):
            consulta["desde"] = self._ahora() - timedelta(minutes=filtros["minutos"])
        filas = incidencia_model.listar(**consulta)
        prohibidos = {sin_tildes(t.lower()) for t in _NO_ATENDIBLES}
        filas = [f for f in filas if sin_tildes(str(f.get("Tipo", "")).strip().lower()) not in prohibidos]
        if ids is not None:
            pedidos = {int(i) for i in ids}
            filas = [f for f in filas if int(f["IdIncidencia"]) in pedidos]
        return filas

    def atender_incidencias(self, ids):
        if not ids:
            return MENSAJE_NADA_QUE_ATENDER
        atendidas = incidencia_model.atender_varias(ids)
        if not atendidas:
            return MENSAJE_NADA_QUE_ATENDER
        if len(atendidas) < len(ids):
            return f"Atendí {len(atendidas)} de {len(ids)}: las demás ya estaban atendidas."
        return f"Atendí {len(atendidas)} incidencia{'s' if len(atendidas) != 1 else ''}."

    def verificar_evidencia(self, numero):
        """(texto, sensible): una evidencia de panico/amenaza se verifica en pantalla, la voz no la nombra."""
        fila = evidencia_model.obtener(numero)
        if fila is None:
            return f"No existe la evidencia {numero}.", False
        estado = hash_service.verificar_archivo(fila["RutaArchivo"], fila["HashSHA256"])
        texto = {
            "integra": f"La evidencia {numero} está íntegra: la firma SHA-256 coincide.",
            "alterada": f"ATENCIÓN: la evidencia {numero} fue alterada o reemplazada: la firma SHA-256 no coincide.",
            "no_encontrado": f"No encuentro el archivo de la evidencia {numero}; no puedo verificarla.",
        }.get(estado, f"No pude leer el archivo de la evidencia {numero}.")
        return texto, es_sensible("listar_evidencias", [fila])

    # ---------------- Telegram (solo se ENVIA; configurarlo es a mano) ----------------
    def telegram_listo(self):
        return telegram_service.configurado()

    @staticmethod
    def _evidencia_enviable(fila):
        """El dict de la evidencia a enviar, o un str con el motivo. Solo FOTOS INTEGRAS: la firma SHA-256 se
        recalcula aqui (otra vez al enviar, no solo al proponer: el archivo pudo cambiar entre ambos momentos)."""
        numero = fila["IdEvidencia"]
        if fila.get("TipoArchivo") != "Foto":
            return f"La evidencia {numero} es un video; solo envío fotos."
        estado = hash_service.verificar_archivo(fila["RutaArchivo"], fila["HashSHA256"])
        if estado == "alterada":
            return (f"La evidencia {numero} fue alterada o reemplazada (la firma SHA-256 no coincide): no la envío.")
        if estado == "no_encontrado":
            return f"No encuentro el archivo de la evidencia {numero}; no puedo enviarla."
        if estado != "integra":
            return f"No pude leer el archivo de la evidencia {numero}; no la envío."
        return {"id": int(numero), "zona": fila.get("Zona", ""), "tipo": fila.get("TipoIncidencia") or "",
                "fecha": str(fila.get("FechaCaptura", ""))[:16], "sensible": es_sensible("listar_evidencias", [fila])}

    def evidencia_para_telegram(self, zona, numero):
        """LECTURA: la evidencia que se enviaria (la ultima foto de la zona, o la numero N) o el motivo de que no se pueda."""
        if numero is not None:
            fila = evidencia_model.obtener(numero)
            if fila is None:
                return f"No existe la evidencia {numero}."
        else:
            filas = evidencia_model.listar(limite=1, zona=zona, tipo_archivo="Foto")
            if not filas:
                return f"No hay evidencias en {zona}." if zona else "No hay evidencias."
            fila = filas[0]
        return self._evidencia_enviable(fila)

    def enviar_prueba_telegram(self):
        """Asincrono: no se afirma 'enviado' antes de saberlo; el resultado real llega a la bitacora como [TELEGRAM]."""
        telegram_service.enviar_mensaje_async(telegram_service.MENSAJE_PRUEBA,
                                              al_terminar=self._c._puente_telegram.resultado.emit)
        return "Enviando la prueba a Telegram; el resultado aparece en la bitácora."

    def enviar_evidencia_telegram(self, id_evidencia):
        """Relee y vuelve a verificar la fila: si ya no se puede enviar, lanza `Rechazo` (no es una confirmacion exitosa)."""
        fila = evidencia_model.obtener(id_evidencia)
        if fila is None:
            raise Rechazo(f"No existe la evidencia {id_evidencia}.")
        evidencia = self._evidencia_enviable(fila)
        if isinstance(evidencia, str):
            raise Rechazo(evidencia)
        puente = self._c._puente_telegram.resultado

        def al_terminar(ok, mensaje):          # el servicio dice 'Alerta enviada': aqui es una evidencia pedida por voz
            puente.emit(ok, f"Evidencia {id_evidencia} enviada a Telegram." if ok else mensaje)

        telegram_service.enviar_foto_async(
            fila["RutaArchivo"],
            f"Evidencia {evidencia['id']} - {evidencia['zona']} - {evidencia['fecha']}\nSHA-256: {fila['HashSHA256']}",
            al_terminar=al_terminar)
        return f"Enviando la evidencia {id_evidencia} a Telegram; el resultado aparece en la bitácora."

    # ---------------- reporte ----------------
    @staticmethod
    def _en_segundo_plano(tarea):
        threading.Thread(target=tarea, daemon=True).start()

    def generar_reporte(self, minutos):
        """El PDF tarda varios segundos con muchas filas: se arma en un hilo aparte (si no, se congelarian camaras, voz y
        temporizadores) y el resultado real llega a la bitacora como [REPORTE], igual que Telegram. La voz solo dice
        que lo esta generando: un error tecnico (BD, disco) se lee en pantalla, no se pronuncia."""
        ahora = self._ahora()
        puente = self._c._puente_reporte

        def tarea():
            try:
                try:
                    datos = reporte_service.datos_del_reporte(minutos, ahora)
                except Exception as error:
                    puente.resultado.emit(f"No pude leer las incidencias para el reporte: {error}")
                    return
                try:
                    ruta = reporte_service.generar_pdf(datos, os.path.join(BASE_DIR, "reportes"), ahora)
                except Exception as error:
                    puente.resultado.emit(f"No pude guardar el reporte: {error}")
                    return
                puente.resultado.emit(f"Reporte guardado: reportes{os.sep}{os.path.basename(ruta)}")
            except Exception:
                traceback.print_exc()          # el hilo nunca debe morir en silencio ni tumbar la app

        self._en_segundo_plano(tarea)
        return "Generando el reporte; el resultado aparece en la bitácora."

    # ---------------- ronda ----------------
    def iniciar_ronda(self):
        """Una vuelta por las zonas con camara activa. La voz no dice tipos ni estados: solo las zonas."""
        zonas = list(self._c.hilos_camara)
        if not zonas:
            return "No hay cámaras activas."
        if self._c.ronda_activa:
            return "Ya hay una ronda en curso."
        if not self._c.iniciar_ronda(zonas, SEGUNDOS_POR_RONDA):
            return "No pude iniciar la ronda."
        return f"Ronda iniciada: {', '.join(zonas)}. {SEGUNDOS_POR_RONDA} s por zona."

    def detener_ronda(self):
        return "Ronda detenida." if self._c.detener_ronda() else "No hay una ronda en curso."
