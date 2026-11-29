"""Tanda 2, Tarea 2: AppController carga los alias de zona UNA vez y ANTES de crear el controlador de monitoreo
(asi la primera orden hablada ya los entiende)."""
from test_app_cableado_fase2 import app  # noqa: F401  (el fixture `app` es el de la Fase 2)

from app.controllers import app_controller
from app.controllers.app_controller import AppController
from app.services.asistente_reglas import alias_de_zona


def test_el_arranque_carga_los_alias_antes_de_crear_el_monitoreo(monkeypatch, app):
    orden = []
    monkeypatch.setattr(app_controller.alias_zona_service, "cargar_en_asistente", lambda *a, **k: orden.append("alias"))
    original = app_controller.crear_controlador_de_monitoreo

    def crear(*args, **kwargs):
        orden.append("monitoreo")
        return original(*args, **kwargs)

    monkeypatch.setattr(app_controller, "crear_controlador_de_monitoreo", crear)

    otra = AppController({"IdUsuario": 1, "NombreCompleto": "Ana", "Rol": "Administrador"}, camaras=[])
    try:
        assert orden == ["alias", "monitoreo"]
    finally:
        otra.detener()


def test_un_alias_de_la_bd_se_entiende_en_una_orden_por_texto(monkeypatch, app):
    monkeypatch.setattr("app.models.zona_alias_model.listar",
                        lambda: [{"IdAlias": 1, "IdZona": 3, "Zona": "Patio", "Alias": "deposito"}])
    otra = AppController({"IdUsuario": 1, "NombreCompleto": "Ana", "Rol": "Administrador"}, camaras=[])
    try:
        assert "deposito" in alias_de_zona("Patio")
    finally:
        otra.detener()
