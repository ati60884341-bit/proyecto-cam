from PySide6.QtWidgets import QDialog, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from app.models import usuario_model

CLAVE_MINIMA = 8


class DialogoPrimerAdmin(QDialog):
    """Base recien creada: la primera cuenta la define quien instala (no hay claves de fabrica)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Crear administrador")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        intro = QLabel("Es la primera vez que se usa CAM en este equipo. Cree la cuenta del administrador.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        formulario = QFormLayout()
        self.txt_nombre, self.txt_usuario = QLineEdit(), QLineEdit()
        self.txt_clave, self.txt_repetir = QLineEdit(), QLineEdit()
        for campo in (self.txt_clave, self.txt_repetir):
            campo.setEchoMode(QLineEdit.EchoMode.Password)
        formulario.addRow("Nombre completo", self.txt_nombre)
        formulario.addRow("Usuario", self.txt_usuario)
        formulario.addRow(f"Clave ({CLAVE_MINIMA} o mas)", self.txt_clave)
        formulario.addRow("Repita la clave", self.txt_repetir)
        layout.addLayout(formulario)

        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet("color: #f87171;")
        layout.addWidget(self.lbl_error)

        self.btn_crear = QPushButton("Crear y continuar")
        self.btn_crear.setObjectName("btnIngresar")    # mismo acento que el boton del login
        self.btn_crear.setDefault(True)
        self.btn_crear.clicked.connect(self._crear)
        layout.addWidget(self.btn_crear)

    def _crear(self):
        nombre, usuario = self.txt_nombre.text().strip(), self.txt_usuario.text().strip()
        clave = self.txt_clave.text()
        if not nombre or not usuario or not clave:
            self.lbl_error.setText("Complete todos los campos.")
        elif len(clave) < CLAVE_MINIMA:
            self.lbl_error.setText(f"La clave debe tener {CLAVE_MINIMA} caracteres o mas.")
        elif clave != self.txt_repetir.text():
            self.lbl_error.setText("Las claves no coinciden.")
        else:
            try:
                usuario_model.crear(nombre, usuario, clave, "Administrador")
            except Exception as exc:
                self.lbl_error.setText(f"No se pudo crear la cuenta: {exc}")
                return
            self.accept()
