import threading

from app.services import api_service
from app.services.api_service import iniciar_api   # la real: conftest la reemplaza en cada test


def test_volver_a_iniciar_sesion_no_arranca_un_segundo_servidor(monkeypatch):
    soltar = threading.Event()
    arranques = []

    class ServidorFalso:
        def __init__(self, config):
            pass

        def run(self):
            arranques.append(1)
            soltar.wait(5)

    monkeypatch.setattr(api_service.uvicorn, "Server", ServidorFalso)
    monkeypatch.setattr(api_service, "_hilo_servidor", None, raising=False)
    monkeypatch.setattr(api_service, "_monitoreo_controller", None)
    primero = iniciar_api("primera sesion", 0)
    segundo = iniciar_api("segunda sesion", 0)
    try:
        assert segundo is primero
        assert api_service._monitoreo_controller == "segunda sesion"   # el celular ve la sesion nueva
    finally:
        soltar.set()
        primero.join(5)
    assert len(arranques) == 1
    # si el servidor anterior murio (puerto ocupado por otro programa), se vuelve a intentar
    assert iniciar_api("tercera", 0) is not primero
