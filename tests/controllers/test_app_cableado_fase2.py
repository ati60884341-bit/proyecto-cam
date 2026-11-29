"""Integracion de la Fase 2: AppController REAL (ventana real y todos sus controladores) con los hilos, el audio, la
red y la BD reemplazados por falsos. Prueba que las piezas nuevas (navegador de pantallas, turnos, atender, fatiga,
verificar) estan cableadas entre si."""
from datetime import datetime

import pytest
from PySide6.QtWidgets import QApplication

from app.controllers.app_controller import AppController
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ
from app.jarvis.nucleo import Entrada
from conftest import AsistenteFalso, AsistenteVozFalso, DetectorAmenazaFalso, GestorDeVozFalso

USUARIO = {"IdUsuario": 1, "NombreCompleto": "Ana", "Rol": "Administrador"}


def _inc(i, tipo="Sabotaje", zona="Patio", atendida=False):
    return {"IdIncidencia": i, "Zona": zona, "Tipo": tipo, "Severidad": "Alta", "Descripcion": "x",
            "FechaHora": f"2026-11-28 10:0{i}:00", "Atendida": atendida}


@pytest.fixture
def app(monkeypatch, tmp_path):
    modulo = "app.controllers.monitoreo_controller"
    monkeypatch.setattr(f"{modulo}.DetectorAmenazaThread", DetectorAmenazaFalso)
    monkeypatch.setattr(f"{modulo}.AsistenteThread", AsistenteFalso)
    monkeypatch.setattr(f"{modulo}.AsistenteVozThread", AsistenteVozFalso)
    monkeypatch.setattr(f"{modulo}.GestorDeVoz", GestorDeVozFalso)
    monkeypatch.setattr(f"{modulo}.iniciar_calentamiento", lambda *a, **k: None)
    monkeypatch.setattr(f"{modulo}.cargar_alias", lambda *a, **k: [])
    estado = {"incidencias": [_inc(1), _inc(2), _inc(3, tipo="Panico"), _inc(4, tipo="Amenaza", zona="Ingreso")],
              "listados": [], "atendidas": [], "turno": None, "cerrados": [], "evidencia": None, "auditoria": []}

    def listar(**kw):
        estado["listados"].append(kw)
        filas = [f for f in estado["incidencias"] if f["IdIncidencia"] not in estado["atendidas"]]
        if kw.get("zona"):
            filas = [f for f in filas if f["Zona"] == kw["zona"]]
        if kw.get("tipo"):
            filas = [f for f in filas if f["Tipo"] == kw["tipo"]]
        if kw.get("excluir_tipos"):
            filas = [f for f in filas if f["Tipo"] not in kw["excluir_tipos"]]
        return sorted(filas, key=lambda f: f["IdIncidencia"], reverse=True)

    def atender_varias(ids):
        hechos = [i for i in ids if i not in estado["atendidas"]
                  and next(f for f in estado["incidencias"] if f["IdIncidencia"] == i)["Tipo"] not in ("Panico", "Amenaza")]
        estado["atendidas"].extend(hechos)
        return hechos

    monkeypatch.setattr("app.models.camara_model.listar", lambda: [])
    monkeypatch.setattr("app.models.zona_model.listar", lambda: [{"Nombre": "Patio", "IdZona": 3},
                                                                  {"Nombre": "Ingreso", "IdZona": 1}])
    monkeypatch.setattr("app.models.incidencia_model.listar", listar)
    monkeypatch.setattr("app.models.incidencia_model.atender_varias", atender_varias)
    monkeypatch.setattr("app.models.incidencia_model.conteo_por_tipo", lambda **kw: [])
    monkeypatch.setattr("app.models.incidencia_model.conteo_por_zona", lambda **kw: [])
    monkeypatch.setattr("app.models.evidencia_model.listar",
                        lambda **kw: [{"IdEvidencia": 9, "Zona": "Patio", "TipoArchivo": "Foto", "RutaArchivo": "f.jpg",
                                       "HashSHA256": "a" * 64, "FechaCaptura": "2026-11-28 10:00:00", "Usuario": None}])
    monkeypatch.setattr("app.models.evidencia_model.obtener", lambda i: estado["evidencia"])
    monkeypatch.setattr("app.models.turno_model.turno_abierto", lambda id_usuario: estado["turno"])
    monkeypatch.setattr("app.models.turno_model.abrir", lambda id_usuario: estado.update(
        turno={"IdTurno": 7, "FechaInicio": datetime(2026, 11, 28, 8, 0)}) or 7)
    monkeypatch.setattr("app.models.turno_model.cerrar", lambda id_turno: estado["cerrados"].append(id_turno))
    monkeypatch.setattr("app.models.turno_model.listar_historial", lambda **kw: [])
    monkeypatch.setattr("app.models.fatiga_model.registrar", lambda *a, **k: None)
    monkeypatch.setattr(
        f"{modulo}.comando_model.registrar",
        lambda id_usuario, comando, resultado, origen=None, confirmada_por=None: estado["auditoria"].append(
            (comando, resultado, origen, confirmada_por)))
    DetectorAmenazaFalso.instancias = []
    AsistenteFalso.instancias = []
    aplicacion = AppController(USUARIO, camaras=[])
    QApplication.processEvents()
    yield type("App", (), dict(a=aplicacion, w=aplicacion.main_window, c=aplicacion.monitoreo_controller,
                               estado=estado, tmp=tmp_path))
    aplicacion.detener()
    QApplication.processEvents()


def _escribir(app, texto):
    app.w.dashboard_view.comando_manual_enviado.emit(texto)


def _bitacora(app):
    return app.w.dashboard_view.texto_log.toPlainText()


def test_abrir_incidencias_con_filtros_deja_la_pantalla_y_el_modelo_con_lo_dicho(app):
    _escribir(app, "abre las incidencias del patio sin atender")

    assert app.w.stack.currentWidget() is app.w.incidencias_view
    assert app.w.incidencias_view.filtros() == {"zona": "Patio", "tipo": None, "solo_sin_atender": True,
                                                "minutos": None}
    assert app.estado["listados"][-1] == {"zona": "Patio", "atendida": False}
    # la pantalla muestra TODO lo sin atender del patio (3 filas, incluida la de panico): nada se oculta a la vista;
    # el TEXTO no dice cuantas (la voz lo diria y delataria si hay un panico)
    assert app.w.incidencias_view.tabla.rowCount() == 3
    assert "Abriendo Incidencias." in _bitacora(app) and "(3)" not in _bitacora(app)


def test_la_ultima_evidencia_del_patio_abre_la_pantalla_y_selecciona_la_fila(app):
    _escribir(app, "muéstrame la última evidencia del patio")

    assert app.w.stack.currentWidget() is app.w.evidencias_view
    assert app.w.evidencias_view.filtros() == {"zona": "Patio", "minutos": None}
    assert app.w.evidencias_view.tabla.currentRow() == 0


def test_atender_propone_y_el_boton_atiende_solo_lo_propuesto_Review_Focus_1(app):
    _escribir(app, "atiende las incidencias del patio")

    assert app.w.tarjeta_confirmacion.isHidden() is False
    assert app.estado["atendidas"] == []
    assert "Atender 2 incidencias sin atender de Patio (Sabotaje: 2)" in app.w.tarjeta_confirmacion.lbl_texto.text()

    app.w.tarjeta_confirmacion.btn_aceptar.click()

    assert app.estado["atendidas"] == [2, 1]                     # lo mas reciente primero; ni 3 (Panico) ni 4
    assert app.w.tarjeta_confirmacion.isHidden() is True
    assert app.estado["auditoria"][-1][2:] == ("boton", "boton")
    assert "Atendí 2 incidencias" in _bitacora(app)


def test_ni_la_tarjeta_ni_la_bitacora_nombran_panico_ni_amenaza_Review_Focus_1(app):
    _escribir(app, "atiende todas")

    descripcion = app.w.tarjeta_confirmacion.lbl_texto.text()
    assert "Panico" not in descripcion and "Amenaza" not in descripcion
    app.w.tarjeta_confirmacion.btn_cancelar.click()
    registro = _bitacora(app).lower()
    assert "panico" not in registro and "pánico" not in registro and "amenaza" not in registro


def test_si_no_queda_nada_atendible_el_mensaje_es_el_mismo_con_o_sin_panico(app):
    app.estado["incidencias"] = [_inc(3, tipo="Panico")]
    _escribir(app, "atiende todas")
    con_panico = _bitacora(app)
    app.estado["incidencias"] = []
    _escribir(app, "atiende todas")

    assert app.w.tarjeta_confirmacion.isHidden() is True
    assert con_panico.count("No hay incidencias sin atender que pueda atender por voz") == 1
    assert _bitacora(app).count("No hay incidencias sin atender que pueda atender por voz") == 2


def test_cerrar_el_turno_pide_confirmacion_cierra_y_pide_el_resumen(app):
    app.estado["turno"] = None
    app.a.turno_controller.abrir()
    assert app.a.turno_controller.id_turno_actual == 7

    _escribir(app, "cierra el turno")
    assert app.w.tarjeta_confirmacion.isHidden() is False and app.estado["cerrados"] == []
    _escribir(app, "sí")

    assert app.estado["cerrados"] == [7] and app.a.turno_controller.id_turno_actual is None
    assert len(AsistenteFalso.instancias) == 1                  # el resumen de cierre


def test_abrir_el_turno_con_confirmacion_y_su_estado(app):
    _escribir(app, "abre el turno")
    _escribir(app, "sí")

    assert app.a.turno_controller.id_turno_actual == 7
    _escribir(app, "¿cuánto llevo de turno?")
    assert "de turno." in _bitacora(app)


def test_sigo_atento_sin_solicitud_no_hace_nada_y_con_solicitud_confirma_Review_Focus_2(app):
    _escribir(app, "sigo atento")
    assert "No hay ninguna solicitud de atención pendiente." in _bitacora(app)
    assert app.c.fatiga.solicitud_activa is False

    app.c.fatiga._solicitar()
    assert app.c.fatiga.solicitud_activa is True
    _escribir(app, "sigo atento")

    assert app.c.fatiga.solicitud_activa is False and "Gracias, confirmado." in _bitacora(app)


def test_sigo_atento_no_resuelve_una_confirmacion_pendiente_y_un_si_no_confirma_la_fatiga(app):
    _escribir(app, "apaga la detección de amenazas")
    app.c.fatiga._solicitar()

    _escribir(app, "sigo atento")
    assert app.w.tarjeta_confirmacion.isHidden() is False and app.c.deteccion_amenaza_activa is True

    app.c.fatiga._solicitar()
    _escribir(app, "sí")                                         # confirma el apagado, no la fatiga
    assert app.c.deteccion_amenaza_activa is False and app.c.fatiga.solicitud_activa is True


def test_verificar_una_evidencia_integra_y_alterada(app):
    import hashlib

    ruta = app.tmp / "manual_1.jpg"
    ruta.write_bytes(b"foto")
    app.estado["evidencia"] = {"RutaArchivo": str(ruta), "HashSHA256": hashlib.sha256(b"foto").hexdigest()}

    _escribir(app, "verifica la evidencia 5")
    assert "La evidencia 5 está íntegra" in _bitacora(app)
    ruta.write_bytes(b"otra")
    _escribir(app, "verifica la evidencia 5")

    assert "ATENCIÓN: la evidencia 5 fue alterada" in _bitacora(app)


def test_verificar_una_evidencia_de_panico_solo_se_dice_neutra_Review_Focus_4(app):
    ruta = app.tmp / "panico_1.jpg"
    ruta.write_bytes(b"foto")
    import hashlib

    app.estado["evidencia"] = {"RutaArchivo": str(ruta), "HashSHA256": hashlib.sha256(b"foto").hexdigest()}

    app.c._atender(Entrada("jarvis verifica la evidencia 5", "voz", ("jarvis verifica la evidencia 5",)))

    assert app.c.voz.dichas == [MENSAJE_SENSIBLE_VOZ]
    assert "La evidencia 5 está íntegra" in _bitacora(app)


def test_detener_no_lanza(app):
    _escribir(app, "apaga la detección de amenazas")

    app.a.detener()

    assert app.c._timer_confirmacion.isActive() is False


@pytest.mark.parametrize("frase", ["jarvis abre incidencias de pánico", "jarvis muéstrame la última alerta de pánico",
                                   "jarvis abre incidencias de amenaza"])
def test_abrir_incidencias_de_panico_o_amenaza_por_voz_solo_dice_el_mensaje_neutro_Review_final_C1(app, frase):
    app.c._atender(Entrada(frase, "voz", (frase,)))

    assert app.c.voz.dichas == [MENSAJE_SENSIBLE_VOZ]
    assert app.w.stack.currentWidget() is app.w.incidencias_view


@pytest.mark.parametrize("frase", ["jarvis abre incidencias sin atender", "jarvis abre incidencias pendientes del ingreso",
                                   "jarvis abre incidencias"])
def test_la_voz_de_abrir_pantalla_nunca_dice_cuantas_filas_hay_Review_final_C1(app, frase):
    app.estado["incidencias"] = [_inc(3, tipo="Panico", zona="Ingreso")]

    app.c._atender(Entrada(frase, "voz", (frase,)))

    dichas = app.c.voz.dichas
    assert dichas == ["Abriendo Incidencias."] and not any(ch.isdigit() for ch in dichas[0])


def test_abrir_el_turno_con_uno_abierto_no_muestra_tarjeta_Review_final_I2(app):
    app.a.turno_controller.abrir()

    _escribir(app, "abre el turno")

    assert app.w.tarjeta_confirmacion.isHidden() is True and "Ya hay un turno abierto." in _bitacora(app)
    assert not any(a[0] == "abre el turno" for a in app.estado["auditoria"])         # sin efecto: no se audita


def test_la_tarjeta_de_una_sola_incidencia_dice_cual_es_Review_final_I3(app):
    app.estado["incidencias"] = [_inc(1), _inc(3, tipo="Panico")]

    _escribir(app, "atiende la última del patio")

    assert "Atender la incidencia 1: Sabotaje en Patio" in app.w.tarjeta_confirmacion.lbl_texto.text()
