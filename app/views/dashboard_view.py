import math

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QPushButton,
    QLabel, QLineEdit, QTextEdit, QCheckBox, QDialog, QScrollArea, QComboBox,
)

from app.views.UI.zona_frame import ZonaFrame

MANUAL_COMANDOS_HTML = """
<h2>Jarvis: háblale al programa como a una persona</h2>
<p>Por <b>voz</b> se activa diciendo <b>"jarvis"</b> al principio de la frase (tras un saludo, ej. "hola jarvis")
o al final (detrás solo "por favor", "gracias"...): <i>"jarvis, ¿puedes acercar el patio?"</i>,
<i>"acerca el patio, jarvis"</i>. Nombrarlo en medio de una frase ("dile a jarvis que...", "acerca jarvis el patio")
no lo activa y la bitácora te avisa: <i>"Di «jarvis» al principio o al final de la frase"</i>. Un tercero que hable cerca del micrófono sin decir
"jarvis" no ejecuta nada. En el campo de texto <b>no hace falta</b> decirlo: escribe la frase tal cual.
Se entienden cortesías ("por favor", "me puedes"), conjugaciones ("acerca", "acércalo") y preguntas libres.</p>
<p>Si el micrófono entiende tu "jarvis" mal (en inglés casi siempre lo transcribe <b>"Charles"</b>, y eso
también activa), pulsa <b>Calibrar «jarvis»</b>, di "jarvis" 5 veces, una por intento, y el programa guarda
cómo te lo transcribe. Durante la calibración ninguna frase hablada se ejecuta (las órdenes escritas en el campo
de texto sí). Se guarda en <i>jarvis_config.json</i>
de este equipo. <b>La palabra de activación no es un control de acceso</b>: quien diga "Charles, toma una foto"
ejecuta.</p>
<p><b>Lo que entendió:</b> bajo la casilla del micrófono aparece <b>Escuché: «...»</b> con lo que
reconoció, para que detectes errores de reconocimiento. La casilla <b>Silenciar la voz de Jarvis</b> deja las
respuestas solo en pantalla.</p>
<p><b>Si no reconoce bien:</b> elige tu micrófono real en el desplegable (no el "por defecto de Windows", que
puede apuntar a un Bluetooth desconectado), habla claro y cerca. Al activar la casilla el micrófono puede tardar
15-20 segundos en conectar ("Conectando microfono..."): es normal. El reconocimiento usa español latino y necesita
internet.</p>
<p>Zonas válidas: <b>ingreso, patio, estacionamiento, pasillo</b> (o el nombre de cualquier zona nueva que hayas
agregado en "Camaras").</p>

<h3>Controlar las cámaras</h3>
<ul>
<li><i>"jarvis, acerca el patio"</i> / <i>"aleja el estacionamiento"</i> / <i>"regresa el zoom a normal en el patio"</i></li>
<li><i>"mueve la cámara del pasillo a la derecha"</i> (izquierda, derecha, arriba, abajo; solo cámaras RTSP con
motor Pan/Tilt y ONVIF, como la Tapo C510W)</li>
<li><i>"amplía el ingreso"</i> o <i>"muéstrame el patio"</i> — pantalla completa de la zona</li>
<li><i>"vista general"</i> — vuelve al centro de monitoreo y cierra las ventanas ampliadas</li>
<li><i>"toma una foto del patio"</i> / <i>"captura el ingreso"</i> — guarda una evidencia firmada SHA-256.
Solo con un verbo de captura y la zona; "foto del patio" a secas es una consulta, no una captura.</li>
</ul>
<p>El zoom es digital, de x1.0 a x3.0 en pasos de x0.5.</p>

<h3>Preguntas sobre los datos</h3>
<p>Escribe o di una pregunta, ej. <i>"qué pasó en el patio en la última hora"</i> o <i>"cuántas
evidencias hay en el ingreso"</i>. Un asistente local (Ollama) la responde; se muestra y se dice en voz alta. Si la
respuesta involucra un pánico o una amenaza, <b>solo se muestra en pantalla</b> y la voz dice "La información
está en pantalla". El botón "Generar resumen del turno" narra las incidencias del turno.</p>

<h3>Detección de amenazas</h3>
<ul>
<li><i>"jarvis, activa la detección de amenazas"</i> — se hace en el acto.</li>
<li><i>"jarvis, apaga la detección de amenazas"</i> — <b>pide confirmación</b> (ver abajo).</li>
</ul>

<h3>Una orden a la vez</h3>
<p>Di <b>una sola orden por frase</b>: <i>"apaga la detección de amenazas y toma una foto"</i> no ejecuta ninguna y
responde <b>"Dime una orden a la vez"</b>. Una pregunta como <i>"¿sí?"</i> no confirma ni cancela: responde con un
"sí" o un "no" claros.</p>

<h3>Confirmar o cancelar</h3>
<p>Lo que desactiva una protección aparece en una <b>tarjeta amarilla arriba de la ventana</b> (visible desde
cualquier pantalla) con cuenta regresiva de <b>15 segundos</b>. Se acepta diciendo <b>"jarvis, sí"</b> ("dale",
"confirmo", "hazlo"), escribiendo "sí" en el campo de texto o con el botón <b>Aceptar</b>; se cancela con
<b>"jarvis, no"</b> ("cancela", "olvídalo"), "no" escrito o el botón <b>Cancelar</b>. Si pasan los
15 segundos <b>no se ejecuta nada</b>. Un "sí" suelto, sin nada pendiente, se ignora.</p>

<h3>Lo que NO se puede por voz (se hace a mano)</h3>
<p>Activar el <b>pánico</b>, <b>eliminar evidencias</b>, <b>quitar cámaras</b>, configurar <b>Telegram</b>,
activar o apagar la detección de <b>gesto</b> y crear usuarios. Si lo pides, Jarvis responde "Eso se hace a mano
en pantalla" y no hace nada.</p>

<h3>Abrir pantallas con filtros</h3>
<ul>
<li><i>"jarvis, abre incidencias"</i>, <i>"ve a evidencias"</i>, <i>"abre la pantalla de reportes"</i> (también
turnos, cámaras y telegram).</li>
<li>Con filtros: <i>"abre las incidencias del patio sin atender"</i>, <i>"abre incidencias de sabotaje de la
última hora"</i> (zona, tipo, "sin atender" y un tiempo que se entienda).</li>
<li><i>"muéstrame la última evidencia del patio"</i> abre Evidencias y deja esa fila marcada.</li>
</ul>
<p>Para abrir la pantalla hay que decir <b>abre</b> o <b>ve a</b>. <i>"muéstrame las incidencias del patio"</i> es una
<b>pregunta</b>: Jarvis la responde en voz alta y no cambia de pantalla.</p>

<h3>Atender incidencias</h3>
<ul>
<li><i>"atiende todas"</i>, <i>"atiende las incidencias del patio"</i>, <i>"atiende las de sabotaje"</i>,
<i>"atiende la última del patio"</i>.</li>
<li><b>Siempre pide confirmación</b> y la tarjeta dice cuántas y de qué tipos. Atiende hasta
<b>50</b> por confirmación; si son más, filtra por zona o tipo.</li>
<li>Las de <b>Pánico y Amenaza</b> <b>no se atienden por voz</b>: se atienden a mano en pantalla. "Atiende todas"
las deja fuera y Jarvis no las nombra.</li>
<li><i>"atiende esa"</i> usa lo que Jarvis te acaba de mostrar (ver «Conversar» abajo).</li>
</ul>

<h3>Turnos, fatiga y estado</h3>
<ul>
<li><i>"abre el turno"</i> y <i>"cierra el turno"</i> piden confirmación (cerrar genera el resumen del turno).
<i>"¿cuánto llevo de turno?"</i> responde el tiempo.</li>
<li><i>"jarvis, sigo atento"</i> (o <i>"estoy atento"</i>) confirma el control de fatiga <b>solo si hay una solicitud
activa</b>. Un "jarvis, sí" nunca lo confirma, y "sigo atento" nunca responde a una confirmación pendiente.</li>
<li><i>"¿qué cámaras están caídas?"</i> informa las cámaras caídas; <i>"reconecta la cámara del patio"</i>
fuerza la reconexión.</li>
</ul>

<h3>Verificar una evidencia</h3>
<p><i>"verifica la evidencia 5"</i> o <i>"¿la evidencia 5 fue alterada?"</i> recalcula la firma SHA-256 del archivo y la
compara con la guardada (solo con el número en dígitos). Si la evidencia es de pánico o amenaza, el resultado
queda en pantalla y la voz dice "La información está en pantalla".</p>

<h3>Conversar: contexto, aclaraciones y sugerencias</h3>
<ul>
<li><b>Contexto (5 minutos)</b>: Jarvis recuerda la última zona, la última acción y las incidencias que te mostró.
Tras <i>"acerca el patio"</i> puedes decir <i>"acércalo más"</i>, <i>"regrésalo"</i>, <i>"otra vez"</i> o
<i>"¿y en el ingreso?"</i>; tras mover una cámara, <i>"un poco más a la derecha"</i>. Pasados 5 minutos sin hablar se
olvida. <i>"¿y ayer?"</i> todavía no se entiende (solo cambia la zona). Lo que se resuelve con el contexto
<b>nunca sube de nivel</b>: <i>"tómale una foto"</i> con la zona del contexto <b>pide confirmación</b>, igual que
<i>"otra vez"</i> tras una captura.</li>
<li><b>Aclaraciones (10 segundos)</b>: si falta un dato (<i>"acerca"</i> sin zona, <i>"mueve la cámara del patio"</i>
sin dirección) Jarvis <b>pregunta</b> y espera una respuesta corta. Para cámaras y pantallas basta decir
<i>"patio"</i>; para lo que <b>escribe</b> (capturar, atender) <b>hay que decir «jarvis»</b> (así un tercero no puede
completar una captura). Una orden nueva cancela la pregunta; si no se entiende repite la pregunta una vez.</li>
<li><b>"atiende esa"</b>: con <i>una</i> incidencia mostrada la propone con la tarjeta; con varias pregunta
<i>"¿Cuál? 1) … 2) …"</i> y respondes <i>"la primera"</i>, <i>"la del patio"</i>, <i>"la de sabotaje"</i>. Nunca ofrece
un pánico ni una amenaza.</li>
<li><b>Sugerencias</b>: <i>"¿qué me recomiendas?"</i>, <i>"¿hay algo pendiente?"</i>, <i>"¿qué reviso?"</i>. Las reglas
proponen una o dos acciones en la tarjeta (pánico o amenaza → ampliar la zona y capturar; sabotaje → abrir sus
incidencias y ampliar; cámara caída → reconectar; nada → vista general) y <b>pide confirmación</b>. Si es por un
pánico o una amenaza, <b>solo se ve en pantalla</b> y la voz dice "La información está en pantalla". En la bitácora
puede aparecer una frase <i>[SUGERENCIA]</i> redactada por el asistente local; nunca cambia lo que se confirma.</li>
<li><b>Voz</b>: <i>"jarvis, silencio"</i> deja de hablar (la pantalla sigue y la casilla se marca); <i>"jarvis, habla otra vez"</i>
la devuelve. <i>"ayuda"</i> o <i>"¿qué puedes hacer?"</i> dice lo que sabe hacer; <i>"hola jarvis"</i> y
<i>"gracias"</i> se responden; <i>"jarvis"</i> a secas muestra <b>"Te escucho."</b> solo en pantalla.</li>
<li><b>Telegram</b> (siempre confirmación): <i>"jarvis, manda una prueba a telegram"</i> o
<i>"jarvis, manda la última evidencia del patio al celular"</i> (también <i>"manda la evidencia 5 al celular"</i>). Solo se
envían <b>fotos íntegras</b> (se recalcula su firma SHA-256 antes de enviar); el resultado real aparece en la bitácora
como <i>[TELEGRAM]</i>. Si Telegram no está configurado, Jarvis lo dice y no propone nada. Si la evidencia es de pánico o
amenaza, solo se ve en pantalla. <b>Configurar</b> Telegram se hace siempre a mano en su pestaña.</li>
<li><b>Reporte</b>: <i>"jarvis, genera el reporte de hoy"</i> (o <i>"de la última hora"</i>, <i>"de las últimas 3 horas"</i>) crea
un PDF de incidencias en la carpeta <i>reportes</i>, con un nombre nuevo cada vez (nunca sobrescribe); se arma en segundo
plano y el nombre del archivo aparece en la bitácora como <i>[REPORTE]</i>. "De ayer" o "de
personal" no se entienden.</li>
<li><b>Ronda</b>: <i>"jarvis, inicia la ronda"</i> amplía cada cámara 10 segundos, una vuelta, y termina sola;
<i>"jarvis, detén la ronda"</i> la para. Si tú pides ampliar una zona o la vista general, la ronda se cancela.</li>
<li><b>Alias de zona</b>: en la pestaña Cámaras, el administrador puede darle otro nombre a una zona (por ejemplo
"depósito" para el Patio) y Jarvis lo entiende. <b>Se crean y se quitan siempre a mano</b>; por voz no se pueden.
Requiere haber corrido <i>db/07_alias_zonas.sql</i>.</li>
<li><b>Cada cámara, sus comandos</b>: los comandos se adaptan a cada cámara. Una cámara <b>fija</b> responde que no se mueve
y solo una <b>PTZ</b> gira; lo sabe porque el radar leyó sus capacidades. <b>buscar o agregar cámaras</b> se hace siempre a
mano en Cámaras &gt; Radar (por voz no: "eso se hace a mano").</li>
</ul>

<h3>Modo pánico silencioso</h3>
<p>No es un comando de voz (para no delatar al operador): activa primero la casilla "Activar deteccion de gesto"
y levanta una mano (o ambas) frente a la cámara de <b>Ingreso</b> durante 3 segundos, o usa el botón "Simular
Modo Panico".</p>
"""


class DashboardView(QWidget):
    comando_manual_enviado = pyqtSignal(str)
    asistente_voz_alternado = pyqtSignal(bool, object)  # activo, indice_microfono (int o None)
    panico_manual = pyqtSignal()
    fatiga_confirmada = pyqtSignal()
    capturar_evidencia = pyqtSignal(str)
    ampliar_zona = pyqtSignal(str)
    reconectar_zona = pyqtSignal(str)
    deteccion_gesto_alternada = pyqtSignal(bool)
    deteccion_amenaza_alternada = pyqtSignal(bool)
    resumen_solicitado = pyqtSignal()
    voz_silenciada = pyqtSignal(bool)   # True = Jarvis solo responde en pantalla
    calibracion_solicitada = pyqtSignal()

    def __init__(self, camaras, parent=None):
        super().__init__(parent)
        self.zona_frames = {}
        self._siguiente_posicion = 0
        self._columnas = 2

        layout_raiz = QHBoxLayout(self)

        # -------- panel izquierdo: zonas (QGridLayout de QFrame, dinamico) --------
        self.panel_zonas = QWidget()
        self.grid = QGridLayout(self.panel_zonas)
        for camara in camaras:
            # una tarjeta por ZONA, nunca por camara: si la lista inicial
            # trae mas de una camara activa para la misma zona (pasa si
            # "quitar camara" dejo una vieja sin desactivar), no se deben
            # crear dos tarjetas huerfanas para esa zona
            self.agregar_zona_frame(camara)

        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(self.panel_zonas)
        layout_raiz.addWidget(desplazable, stretch=3)

        # -------- panel derecho: asistente de voz, panico, fatiga --------
        panel_derecho_widget = QWidget()
        panel_derecho_widget.setMaximumWidth(360)
        panel_derecho = QVBoxLayout(panel_derecho_widget)

        grupo_voz = QGroupBox("Asistente de comandos de voz")
        v = QVBoxLayout(grupo_voz)

        v.addWidget(QLabel("Microfono:"))
        self.combo_microfono = QComboBox()
        self.combo_microfono.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_microfono.setMinimumContentsLength(20)
        self.combo_microfono.addItem("Usar el microfono por defecto de Windows", None)
        for indice, nombre in self._listar_microfonos():
            self.combo_microfono.addItem(f"{indice}: {nombre}", indice)
        v.addWidget(self.combo_microfono)

        self.chk_voz = QCheckBox("Activar microfono (manos libres)")
        self.chk_voz.toggled.connect(
            lambda activo: self.asistente_voz_alternado.emit(activo, self.combo_microfono.currentData())
        )
        v.addWidget(self.chk_voz)
        self.lbl_estado_voz = QLabel("Asistente apagado")
        v.addWidget(self.lbl_estado_voz)
        self.lbl_escucho = QLabel("Escuché: —")   # lo que reconocio el microfono, para detectar errores de reconocimiento
        self.lbl_escucho.setWordWrap(True)
        v.addWidget(self.lbl_escucho)
        self.chk_silencio = QCheckBox("Silenciar la voz de Jarvis (solo pantalla)")
        self.chk_silencio.toggled.connect(self.voz_silenciada.emit)
        v.addWidget(self.chk_silencio)
        self.btn_calibrar = QPushButton("Calibrar «jarvis»")
        self.btn_calibrar.setToolTip("Di «jarvis» 5 veces para que el programa aprenda cómo te lo transcribe el micrófono")
        self.btn_calibrar.clicked.connect(self.calibracion_solicitada.emit)
        v.addWidget(self.btn_calibrar)
        self.lbl_calibracion = QLabel("")
        self.lbl_calibracion.setWordWrap(True)
        v.addWidget(self.lbl_calibracion)

        fila_manual = QHBoxLayout()
        self.campo_comando = QLineEdit()
        self.campo_comando.setPlaceholderText('Ej: "patio ampliar"')
        fila_manual.addWidget(self.campo_comando)
        btn_enviar = QPushButton("Enviar")
        btn_enviar.clicked.connect(self._emitir_comando_manual)
        self.campo_comando.returnPressed.connect(self._emitir_comando_manual)
        fila_manual.addWidget(btn_enviar)
        v.addLayout(fila_manual)

        self.btn_resumen = QPushButton("Generar resumen del turno")
        self.btn_resumen.clicked.connect(self.resumen_solicitado.emit)
        v.addWidget(self.btn_resumen)

        btn_manual = QPushButton("Ver manual de comandos")
        btn_manual.clicked.connect(self._mostrar_manual)
        v.addWidget(btn_manual)
        panel_derecho.addWidget(grupo_voz)

        grupo_panico = QGroupBox("Modo panico silencioso")
        p = QVBoxLayout(grupo_panico)
        p.addWidget(QLabel("Gesto: una o ambas manos arriba, 3 segundos, frente a la camara de Ingreso."))
        self.chk_gesto = QCheckBox("Activar deteccion de gesto (usa mas CPU/RAM)")
        self.chk_gesto.toggled.connect(self.deteccion_gesto_alternada.emit)
        p.addWidget(self.chk_gesto)
        self.lbl_estado_gesto = QLabel("Deteccion de gesto: desactivada")
        p.addWidget(self.lbl_estado_gesto)
        self.btn_panico = QPushButton("Simular Modo Panico (manual)")
        self.btn_panico.setStyleSheet("background:#7a1f1f; color:white; font-weight:bold;")
        self.btn_panico.clicked.connect(self.panico_manual.emit)
        p.addWidget(self.btn_panico)
        panel_derecho.addWidget(grupo_panico)

        grupo_amenaza = QGroupBox("Deteccion de amenazas (modelo de visión)")
        am = QVBoxLayout(grupo_amenaza)
        self.chk_amenaza = QCheckBox("Deteccion de amenazas activa (desmarcar para apagar)")
        self.chk_amenaza.setChecked(True)
        self.chk_amenaza.toggled.connect(self.deteccion_amenaza_alternada.emit)
        am.addWidget(self.chk_amenaza)
        self.lbl_estado_amenaza = QLabel("Deteccion de amenazas: activa")
        am.addWidget(self.lbl_estado_amenaza)
        panel_derecho.addWidget(grupo_amenaza)

        grupo_fatiga = QGroupBox("Auditor de fatiga (dead man's switch)")
        f = QVBoxLayout(grupo_fatiga)
        self.lbl_fatiga = QLabel("Sin solicitudes pendientes.")
        f.addWidget(self.lbl_fatiga)
        self.btn_confirmar = QPushButton("Confirmo que sigo atento")
        self.btn_confirmar.setEnabled(False)
        self.btn_confirmar.clicked.connect(self.fatiga_confirmada.emit)
        f.addWidget(self.btn_confirmar)
        self.set_boton_confirmar_urgente(False)
        panel_derecho.addWidget(grupo_fatiga)

        grupo_registro = QGroupBox("Bitacora de eventos")
        r = QVBoxLayout(grupo_registro)
        self.texto_log = QTextEdit()
        self.texto_log.setReadOnly(True)
        r.addWidget(self.texto_log)
        panel_derecho.addWidget(grupo_registro, stretch=1)

        layout_raiz.addWidget(panel_derecho_widget, stretch=0)

    def set_deteccion_amenaza(self, activo):
        """Deja la casilla en `activo` sin emitir la senal (el cambio ya lo hizo quien llama)."""
        bloqueado = self.chk_amenaza.blockSignals(True)
        self.chk_amenaza.setChecked(bool(activo))
        self.chk_amenaza.blockSignals(bloqueado)

    def set_silencio(self, silenciado):
        """Deja la casilla de silencio en `silenciado` sin emitir la senal (el cambio ya lo hizo quien llama)."""
        bloqueado = self.chk_silencio.blockSignals(True)
        self.chk_silencio.setChecked(bool(silenciado))
        self.chk_silencio.blockSignals(bloqueado)

    # ---------------- zonas / camaras ----------------
    def _agregar_tile(self, camara):
        zf = ZonaFrame(camara["Zona"], camara["Nombre"])
        zf.capturar_evidencia.connect(self.capturar_evidencia.emit)
        zf.ampliar_zona.connect(self.ampliar_zona.emit)
        zf.reconectar_zona.connect(self.reconectar_zona.emit)
        fila, columna = divmod(self._siguiente_posicion, self._columnas)
        self.grid.addWidget(zf, fila, columna)
        self._siguiente_posicion += 1
        self.zona_frames[camara["Zona"]] = zf
        return zf

    def agregar_zona_frame(self, camara):
        """Usado por el controlador al agregar una camara nueva (cualquier
        marca). Si la zona ya tenia un tile, se reutiliza (se reemplaza la
        camara que alimenta ese recuadro, incluso si estaba quitada); si es
        una zona nueva, se agrega un recuadro nuevo a la grilla."""
        existente = self.zona_frames.get(camara["Zona"])
        if existente:
            existente.titulo.setText(f"{camara['Zona']}  —  {camara['Nombre']}")
            existente.video_label.setText("Conectando...")
            existente._set_botones_habilitados(True)
            return existente
        return self._agregar_tile(camara)

    def marcar_zona_removida(self, zona):
        tile = self.zona_frames.get(zona)
        if tile:
            tile.actualizar_estado("removida")

    @staticmethod
    def _listar_microfonos():
        """Solo dispositivos que de verdad son entrada de audio (con
        pyaudio): usar el microfono por defecto de Windows a veces termina
        escuchando un Bluetooth desconectado en vez del microfono real."""
        try:
            import pyaudio
            p = pyaudio.PyAudio()
            dispositivos = []
            for i in range(p.get_device_count()):
                info = p.get_device_info_by_index(i)
                if info.get("maxInputChannels", 0) > 0:
                    dispositivos.append((i, info.get("name", f"Dispositivo {i}")))
            p.terminate()
            return dispositivos
        except Exception:
            return []

    def _emitir_comando_manual(self):
        texto = self.campo_comando.text().strip()
        if texto:
            self.comando_manual_enviado.emit(texto)
            self.campo_comando.clear()

    def _mostrar_manual(self):
        dialogo = QDialog(self)
        dialogo.setWindowTitle("Manual de comandos de voz")
        dialogo.resize(560, 600)
        layout = QVBoxLayout(dialogo)
        texto = QTextEdit()
        texto.setReadOnly(True)
        texto.setHtml(MANUAL_COMANDOS_HTML)
        layout.addWidget(texto)
        dialogo.exec()

    def registrar_evento(self, texto):
        # el texto puede traer datos de la red (modelo, nombre...): se inserta como TEXTO PLANO, nunca se interpreta como HTML
        # (append() lo interpretaria; escapar tampoco sirve: mostraria '&amp;' literal)
        cursor = self.texto_log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if not self.texto_log.document().isEmpty():
            cursor.insertBlock()
        cursor.insertText(str(texto))
        self.texto_log.verticalScrollBar().setValue(self.texto_log.verticalScrollBar().maximum())

    def zona_widget(self, nombre_zona):
        return self.zona_frames.get(nombre_zona)

    def set_boton_confirmar_urgente(self, urgente):
        """Pone el boton de fatiga en rojo cuando hay que confirmar: si se
        queda gris (habilitado pero sin cambiar de color) no se nota que ya
        toca hacer clic."""
        if urgente:
            self.btn_confirmar.setStyleSheet(
                "background:#c0392b; color:white; font-weight:bold; border:2px solid #ff6b5b;"
            )
        else:
            self.btn_confirmar.setStyleSheet("")
