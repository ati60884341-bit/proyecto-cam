import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.controllers.app_controller import AppController
from app.services import api_service

USUARIO = {"NombreUsuario": "u", "NombreCompleto": "U", "Rol": "Admin"}


class _Hilo:
    def obtener_ultimo_jpeg(self):
        return b"jpg"

    def obtener_buffer_jpeg_brillante(self):
        return [b"1", b"2", b"3"]


@pytest.fixture
def sesion_abierta(monkeypatch):
    monkeypatch.setattr(api_service, "_secreto_jwt", "s" * 64)
    monkeypatch.setattr(api_service, "_monitoreo_controller", SimpleNamespace(hilos_camara={"a": _Hilo()}))
    monkeypatch.setattr(api_service.usuario_model, "autenticar", lambda *a: USUARIO)
    monkeypatch.setattr(api_service.incidencia_model, "listar", lambda *a: ["incidencia"])
    return "Bearer " + api_service.login({"usuario": "u", "clave": "c"})["token"]


def test_al_cerrar_sesion_el_token_del_celular_deja_de_valer(sesion_abierta):
    assert api_service.incidencias(authorization=sesion_abierta) == ["incidencia"]
    api_service.cerrar_sesion()
    with pytest.raises(HTTPException) as error:
        api_service.incidencias(authorization=sesion_abierta)
    assert error.value.status_code == 401


def test_sin_sesion_en_el_programa_el_celular_no_puede_entrar(sesion_abierta):
    api_service.cerrar_sesion()
    with pytest.raises(HTTPException) as error:
        api_service.login({"usuario": "u", "clave": "c"})
    assert error.value.status_code == 503


@pytest.mark.parametrize("ruta", [api_service.stream_camara, api_service.rewind_camara])
def test_al_cerrar_sesion_se_corta_el_video_que_ya_se_estaba_viendo(sesion_abierta, monkeypatch, ruta):
    monkeypatch.setattr(api_service, "INTERVALO_STREAM_SEG", 0)
    video = ruta("a", authorization=sesion_abierta)

    async def ver():
        cuadros = video.body_iterator.__aiter__()
        await cuadros.__anext__()
        api_service.cerrar_sesion()
        with pytest.raises(StopAsyncIteration):
            await cuadros.__anext__()

    asyncio.run(ver())


def test_el_programa_corta_el_acceso_del_celular_al_cerrar_sesion(monkeypatch):
    cortar = MagicMock()
    monkeypatch.setattr(api_service, "cerrar_sesion", cortar, raising=False)
    AppController.detener(MagicMock())
    cortar.assert_called_once()
