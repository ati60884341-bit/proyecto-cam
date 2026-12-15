from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QCheckBox, QPushButton,
    QMessageBox, QScrollArea, QFrame,
)

from app.deteccion.modelos import limpiar_texto, nombre_equipo
from app.deteccion.adaptador import ACCESOS, TIPOS, es_grabador as _es_grabador_info
from app.views.UI.desplegable import Desplegable
from app.views.UI.iconos import icono, pixmap_icono
from app.views.UI.iconos_camara import icono as icono_categoria
from app.views.UI.panel_mi_red import PanelMiRed
from app.views.UI.radar_animado import RadarAnimado

ESTILO_TARJETA = (
    "QFrame#tarjetaRadar { background: rgba(23, 27, 36, 230); border: 1px solid #2a303c; border-radius: 10px; }"
)
ESTILO_BOTON_BUSCAR = (
    "QPushButton { background: #1f8f86; color: white; font-weight: bold; font-size: 14px;"
    " padding: 10px 26px; border-radius: 10px; }"
    "QPushButton:hover { background: #26a89e; }"
)


def _es_grabador(info):
    return _es_grabador_info(info)


def texto_cuidado(c):
    """El resultado de «Revisar hora y seguridad» como lineas de texto. Todo se limpia: nada de lo que dijo la red llega crudo."""
    lineas = []
    hora = c.get("hora")
    if hora:
        origen = "internet" if hora.get("fuente") == "internet" else "el reloj de esta PC"
        d = abs(hora.get("diferencia_seg") or 0)
        lineas.append(f"Hora de la cámara: difiere {d:.0f} s de {origen}." if hora.get("desviada")
                      else f"Hora de la cámara: en hora (±{d:.0f} s de {origen}).")
        if hora.get("reloj_equipo_desviado"):
            lineas.append("El reloj de esta PC difiere de internet.")
    elif c.get("mensaje_hora"):
        lineas.append(c["mensaje_hora"])
    if "hallazgos" in c:
        if c["hallazgos"] is None:
            lineas.append("No se pudo auditar este equipo.")
        elif not c["hallazgos"]:
            lineas.append("Sin hallazgos de seguridad.")
        for h in c["hallazgos"] or []:
            lineas.append(f"[{str(h.get('gravedad', '')).upper()}] {h.get('titulo', '')}: {h.get('explicacion', '')} "
                          f"{h.get('recomendacion', '')}")
    return "\n".join(limpiar_texto(linea, 300) for linea in lineas)


def _texto_plano(texto):
    """Lo que llega de la red (marca, modelo, motivos) es hostil: se muestra SIEMPRE como texto, nunca como HTML."""
    etiqueta = QLabel(texto)
    etiqueta.setTextFormat(Qt.TextFormat.PlainText)
    return etiqueta


class TarjetaEquipo(QFrame):
    """Un equipo encontrado: icono, que es, su IP y botones directos."""

    def __init__(self, info, al_usar_camara, al_usar_grabador, al_reintentar, parent=None, al_revisar=None,
                 al_corregir=None, cuidado=None):
        super().__init__(parent)
        self.setObjectName("tarjetaRadar")
        self.setStyleSheet(ESTILO_TARJETA)
        fila = QHBoxLayout(self)

        icono_lbl = QLabel()
        categoria = info.get("categoria")
        if categoria:
            icono_lbl.setPixmap(icono_categoria(categoria, 34).pixmap(34, 34))     # un icono propio por categoria de equipo
        else:
            icono_lbl.setPixmap(pixmap_icono("dvr" if _es_grabador(info) else "camaras", "#36d6c9", 34))
        icono_lbl.setFixedSize(42, 42)
        icono_lbl.setStyleSheet("border: none;")
        fila.addWidget(icono_lbl)

        desconocida = info["marca"] == "Desconocida"
        titulo = "Equipo sin identificar" if desconocida else nombre_equipo(info["marca"], info["modelo"])
        if categoria:
            que_es = TIPOS.get(categoria, TIPOS["desconocida"])
            if _es_grabador(info) and info.get("canales_detectados", 1) > 1 and categoria != "canal_dvr":
                que_es += f" con {info['canales_detectados']} canales"
            acceso = ACCESOS.get(info.get("acceso"))
            if acceso:
                que_es += f"  ·  {acceso}"
        elif _es_grabador(info):
            que_es = f"Grabador con {info['canales_detectados']} canales"
        elif desconocida:
            que_es = "Pide usuario y clave para identificarse"
        else:
            que_es = "Camara"
        textos = QVBoxLayout()
        lbl_titulo = _texto_plano(titulo)
        lbl_titulo.setStyleSheet("font-weight: bold; font-size: 13px; border: none;")
        textos.addWidget(lbl_titulo)
        lbl_detalle = _texto_plano(f"{info['ip']}  ·  {que_es}")
        lbl_detalle.setStyleSheet("color: #9aa6b3; border: none;")
        textos.addWidget(lbl_detalle)
        motivos = "; ".join(str(m) for m in (info.get("motivos") or {}).values())
        if motivos:
            lbl_motivo = _texto_plano(motivos)           # por que no se pudo saber la marca, el modelo o el tipo
            lbl_motivo.setWordWrap(True)
            lbl_motivo.setStyleSheet("color: #d6b35a; font-size: 11px; border: none;")
            textos.addWidget(lbl_motivo)
        if cuidado:
            lbl_cuidado = _texto_plano(texto_cuidado(cuidado))      # hora y seguridad: texto plano, venga de donde venga
            lbl_cuidado.setWordWrap(True)
            lbl_cuidado.setStyleSheet("color: #c9d1d9; font-size: 11px; border: none;")
            textos.addWidget(lbl_cuidado)
        if info.get("aviso_firmware"):
            lineas_aviso = [limpiar_texto(linea, 800) for linea in info["aviso_firmware"].splitlines()]
            lbl_aviso = _texto_plano(chr(10).join(lineas_aviso))     # sugerencia del catalogo firmado, no certeza
            lbl_aviso.setWordWrap(True)
            lbl_aviso.setStyleSheet("color: #d6b35a; font-size: 11px; border: none;")
            textos.addWidget(lbl_aviso)
        self.setToolTip(
            f"Encontrado por: {info.get('metodo')}\nPuerto ONVIF: {info.get('puerto_onvif') or '-'}\n"
            f"Confianza: {info.get('confianza') or '-'}\nMAC: {info.get('mac') or '-'}\n"
            f"Firmware: {info.get('firmware') or '-'}\nN.º de serie: {info.get('numero_serie') or '-'}"
        )
        fila.addLayout(textos, stretch=1)

        # los botones secundarios van en una segunda fila bajo el texto: en la fila de la derecha solo caben los de «Agregar»
        # (con todos juntos, «Agregar como DVR/NVR» quedaba cortado por el borde de la ventana)
        secundarios = QHBoxLayout()
        if desconocida or info.get("acceso") in ("sin_credenciales", "sin_onvif"):
            btn_reintentar = QPushButton(" Probar con usuario/clave")
            btn_reintentar.setToolTip("Usa el usuario y la clave de \"Opciones\" (arriba) solo para este equipo")
            btn_reintentar.clicked.connect(al_reintentar)
            secundarios.addWidget(btn_reintentar)
        if al_revisar is not None:
            btn_revisar = QPushButton(" Revisar hora y seguridad")
            btn_revisar.setToolTip("Compara la hora de la camara y revisa, sin probar claves, lo que el equipo deja ver")
            btn_revisar.clicked.connect(al_revisar)
            secundarios.addWidget(btn_revisar)
        hora = (cuidado or {}).get("hora") or {}
        if al_corregir is not None and hora.get("desviada") and hora.get("fuente") == "internet":
            btn_corregir = QPushButton(" Corregir hora")
            btn_corregir.setToolTip("Pone la hora de la camara con la de internet (pide la clave de Opciones)")
            btn_corregir.clicked.connect(al_corregir)
            secundarios.addWidget(btn_corregir)
        if secundarios.count():
            secundarios.addStretch()
            textos.addLayout(secundarios)
        btn_camara = QPushButton(" Agregar como camara")
        btn_camara.setIcon(icono("camaras", "#e7e9ee", 16))
        btn_camara.setIconSize(QSize(16, 16))
        btn_camara.clicked.connect(al_usar_camara)
        btn_grabador = QPushButton(" Agregar como DVR/NVR")
        btn_grabador.setIcon(icono("dvr", "#e7e9ee", 16))
        btn_grabador.setIconSize(QSize(16, 16))
        btn_grabador.clicked.connect(al_usar_grabador)
        # el boton que probablemente corresponde va resaltado
        recomendado = btn_grabador if _es_grabador(info) else btn_camara
        recomendado.setStyleSheet("QPushButton { background: #1f8f86; color: white; }")
        fila.addWidget(btn_camara)
        fila.addWidget(btn_grabador)


class RadarView(QWidget):
    """Pestana "Radar de camaras": busca solo las camaras y grabadores de la
    red (sin saber su IP), como SADP de Hikvision o ConfigTool de Dahua.
    La marca/modelo son reales (el equipo se identifica via ONVIF); si es
    camara o grabador es una estimacion por cantidad de canales."""

    escanear_solicitado = Signal(dict)  # {escaneo_completo, usuario, clave}
    reintentar_solicitado = Signal(dict)  # {ip, usuario, clave}
    usar_en_camaras_solicitado = Signal(dict)
    usar_en_dvr_solicitado = Signal(dict)
    revisar_solicitado = Signal(dict)  # {ip, usuario, clave}: hora y seguridad de un equipo
    corregir_hora_solicitado = Signal(dict)  # {ip, usuario, clave}
    abierto = Signal()  # la primera vez que se muestra en la sesion (el controlador consulta el catalogo)
    actualizar_catalogo_solicitado = Signal()
    demo_alternado = Signal(bool)  # modo demostracion (equipos de prueba simulados)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dispositivos = {}  # ip -> info, en orden de llegada
        self._cuidado = {}  # ip -> resultado de revisar hora y seguridad
        self._abierto_emitido = False
        self._escaneando = False

        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        contenido = QWidget()
        scroll.setWidget(contenido)
        externo.addWidget(scroll)
        layout = QVBoxLayout(contenido)

        encabezado = QHBoxLayout()
        icono_titulo = QLabel()
        icono_titulo.setPixmap(pixmap_icono("radar", "#36d6c9", 30))
        encabezado.addWidget(icono_titulo)
        titulos = QVBoxLayout()
        titulo = QLabel("Radar de camaras")
        titulo.setStyleSheet("font-size: 18px; font-weight: bold;")
        titulos.addWidget(titulo)
        subtitulo = QLabel("Encuentra las camaras y grabadores conectados a esta red. No hace falta saber su IP.")
        subtitulo.setStyleSheet("color: #9aa6b3;")
        titulos.addWidget(subtitulo)
        encabezado.addLayout(titulos, stretch=1)
        layout.addLayout(encabezado)

        self.radar = RadarAnimado()
        layout.addWidget(self.radar)

        self.lbl_progreso = QLabel("Pulse \"Buscar camaras\" para empezar.")
        self.lbl_progreso.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_progreso.setStyleSheet("color: #9aa6b3;")
        layout.addWidget(self.lbl_progreso)

        self.btn_escanear = QPushButton(" Buscar camaras")
        self.btn_escanear.setIcon(icono("radar", "#ffffff", 20))
        self.btn_escanear.setIconSize(QSize(20, 20))
        self.btn_escanear.setStyleSheet(ESTILO_BOTON_BUSCAR)
        self.btn_escanear.clicked.connect(self._emitir_escanear)
        self.btn_catalogo = QPushButton(" Actualizar catálogo")
        self.btn_catalogo.setToolTip("Descarga el catalogo de huellas firmado (marcas, puertos y avisos de firmware).\n"
                                     "Si no hay internet o algo no valida, se sigue con el ultimo catalogo bueno.")
        self.btn_catalogo.clicked.connect(self.actualizar_catalogo_solicitado.emit)
        fila_acciones = QHBoxLayout()
        fila_acciones.addStretch()
        fila_acciones.addWidget(self.btn_escanear)
        fila_acciones.addWidget(self.btn_catalogo)
        fila_acciones.addStretch()
        layout.addLayout(fila_acciones)

        opciones = QWidget()
        v_opciones = QVBoxLayout(opciones)
        v_opciones.setContentsMargins(0, 0, 0, 0)
        self.chk_completo = QCheckBox("Busqueda profunda: revisa toda la red (hasta 1 minuto)")
        self.chk_completo.setToolTip(
            "Ademas de la busqueda rapida (ONVIF, unos segundos), prueba las 254 direcciones\n"
            "de la red por el puerto de video 554: encuentra equipos con ONVIF apagado."
        )
        v_opciones.addWidget(self.chk_completo)
        self.chk_demo = QCheckBox("Modo demostración (equipos de prueba simulados)")
        self.chk_demo.setToolTip(
            "15 camaras, NVR y DVR de varias marcas, simulados: no toca la red ni la base de datos.\n"
            "Para darles usuario y clave use admin / demo1234."
        )
        self.chk_demo.toggled.connect(self.demo_alternado.emit)
        v_opciones.addWidget(self.chk_demo)
        fila_credenciales = QHBoxLayout()
        fila_credenciales.addWidget(QLabel("Usuario:"))
        self.campo_usuario = QLineEdit()
        self.campo_usuario.setPlaceholderText("admin")
        fila_credenciales.addWidget(self.campo_usuario)
        fila_credenciales.addWidget(QLabel("Clave:"))
        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        fila_credenciales.addWidget(self.campo_clave)
        v_opciones.addLayout(fila_credenciales)
        ayuda = QLabel("Opcional. Algunas camaras (ej. Tapo) solo dicen su marca si se les da usuario y clave.")
        ayuda.setStyleSheet("color: #9aa6b3; font-size: 11px;")
        v_opciones.addWidget(ayuda)
        v_opciones.addWidget(PanelMiRed())
        layout.addWidget(Desplegable("Opciones (busqueda profunda, usuario/clave, red de esta PC)", opciones))

        self.lbl_resultados = QLabel()
        self.lbl_resultados.setStyleSheet("font-weight: bold; font-size: 14px; color: #7fd6e8;")
        layout.addWidget(self.lbl_resultados)
        self.lista = QVBoxLayout()
        layout.addLayout(self.lista)
        layout.addStretch(1)

    # ---------------- escaneo ----------------
    def _emitir_escanear(self):
        self._dispositivos = {}
        self._limpiar_tarjetas()
        self.lbl_resultados.setText("")
        self.escanear_solicitado.emit({
            "escaneo_completo": self.chk_completo.isChecked(),
            "usuario": self.campo_usuario.text().strip() or "admin",
            "clave": self.campo_clave.text(),
        })

    def set_escaneando(self, activo):
        self._escaneando = activo
        self.btn_escanear.setEnabled(not activo)
        self.chk_completo.setEnabled(not activo)
        self.btn_escanear.setText(" Buscando..." if activo else " Buscar de nuevo")
        if activo:
            self.radar.iniciar()
        else:
            self.radar.detener()
            self._mostrar_resultados()

    def actualizar_progreso(self, texto):
        self.lbl_progreso.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_progreso.setText(texto)

    def set_demo(self, activo):
        """Marca o desmarca la casilla sin emitir la senal (el controlador la revierte si no se puede)."""
        self.chk_demo.blockSignals(True)
        self.chk_demo.setChecked(activo)
        self.chk_demo.blockSignals(False)

    def limpiar(self):
        self._dispositivos = {}
        self._cuidado = {}
        self._limpiar_tarjetas()
        self.lbl_resultados.setText("")

    def showEvent(self, evento):
        super().showEvent(evento)
        if not self._abierto_emitido:
            self._abierto_emitido = True
            self.abierto.emit()

    def permitir_escanear(self, permitido):
        self.btn_escanear.setEnabled(permitido and not self._escaneando)
        self.btn_catalogo.setEnabled(permitido)
        self.chk_demo.setEnabled(permitido)

    def agregar_dispositivo(self, info):
        """Llega uno por hallazgo, mientras se busca (o al reintentar una IP
        con usuario/clave: reemplaza su tarjeta en vez de duplicarla)."""
        self._dispositivos[info["ip"]] = info
        self.radar.agregar_punto(info["ip"])
        if self._escaneando:
            n = len(self._dispositivos)
            self.lbl_resultados.setText(f"{n} equipo{'s' if n != 1 else ''} encontrado{'s' if n != 1 else ''}...")
        else:
            self._mostrar_resultados()

    def _limpiar_tarjetas(self):
        while self.lista.count():
            widget = self.lista.takeAt(0).widget()
            if widget:
                widget.deleteLater()

    def _mostrar_resultados(self):
        self._limpiar_tarjetas()
        n = len(self._dispositivos)
        if not n:
            self.lbl_resultados.setText("No se encontro ningun equipo.")
            consejo = QLabel(
                "Revise que esta PC este en la misma red (WiFi o cable) que las camaras, "
                "o active la busqueda profunda en \"Opciones\"."
            )
            consejo.setWordWrap(True)
            consejo.setStyleSheet("color: #9aa6b3;")
            self.lista.addWidget(consejo)
            return
        self.lbl_resultados.setText(f"{n} equipo{'s' if n != 1 else ''} encontrado{'s' if n != 1 else ''}")
        for ip in self._dispositivos:
            self.lista.addWidget(TarjetaEquipo(
                self._dispositivos[ip],
                al_usar_camara=lambda _=False, i=ip: self._emitir_usar_en_camaras(i),
                al_usar_grabador=lambda _=False, i=ip: self._emitir_usar_en_dvr(i),
                al_reintentar=lambda _=False, i=ip: self._emitir_reintentar(i),
                al_revisar=lambda _=False, i=ip: self._emitir_revisar(i),
                al_corregir=lambda _=False, i=ip: self._emitir_corregir(i),
                cuidado=self._cuidado.get(ip),
            ))

    # ---------------- acciones ----------------
    def _credenciales_escritas(self):
        """Usuario/clave escritos en Opciones: se llevan a "Camaras"/"NVR-DVR"
        para no tener que escribirlos dos veces."""
        return self.campo_usuario.text().strip(), self.campo_clave.text()

    def _emitir_usar_en_camaras(self, ip):
        usuario, clave = self._credenciales_escritas()
        self.usar_en_camaras_solicitado.emit(dict(self._dispositivos[ip], usuario=usuario, clave=clave))

    def _emitir_usar_en_dvr(self, ip):
        info = self._dispositivos[ip]
        if not _es_grabador(info):
            confirmacion = QMessageBox.question(
                self, "Confirmar",
                "Este equipo parece una camara suelta (1 sola fuente de video), no un grabador. "
                "¿Agregarlo como DVR/NVR de todas formas?",
            )
            if confirmacion != QMessageBox.StandardButton.Yes:
                return
        usuario, clave = self._credenciales_escritas()
        self.usar_en_dvr_solicitado.emit(dict(info, usuario=usuario, clave=clave))

    def mostrar_cuidado(self, ip, resultado):
        """El resultado de revisar la hora y la seguridad de `ip`: se muestra en su tarjeta."""
        self._cuidado[ip] = resultado
        if not self._escaneando:
            self._mostrar_resultados()

    def _credenciales_de_cuidado(self, ip):
        return {"ip": ip, "usuario": self.campo_usuario.text().strip() or "admin", "clave": self.campo_clave.text()}

    def _emitir_revisar(self, ip):
        self.revisar_solicitado.emit(self._credenciales_de_cuidado(ip))      # sin clave igual audita (no la necesita)

    def _emitir_corregir(self, ip):
        if not self.campo_clave.text():
            QMessageBox.information(
                self, "Falta la clave",
                "Abra \"Opciones\" (arriba), escriba el usuario y la clave de la camara y vuelva a pulsar \"Corregir hora\".",
            )
            return
        self.corregir_hora_solicitado.emit(self._credenciales_de_cuidado(ip))

    def _emitir_reintentar(self, ip):
        if not self.campo_clave.text():
            QMessageBox.information(
                self, "Falta la clave",
                "Abra \"Opciones\" (arriba), escriba el usuario y la clave de la camara y vuelva a probar.",
            )
            return
        self.reintentar_solicitado.emit({
            "ip": ip,
            "usuario": self.campo_usuario.text().strip() or "admin",
            "clave": self.campo_clave.text(),
        })
