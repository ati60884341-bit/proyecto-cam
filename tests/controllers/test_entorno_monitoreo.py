import os

import numpy as np
import pytest

from app.controllers.entorno_monitoreo import EntornoMonitoreo
from app.jarvis.acciones import Rechazo
from conftest import CamaraFalsa, DialogoFalsoBase


class DialogoFalso(DialogoFalsoBase):
    instancias = []

    def __init__(self, zona, padre=None):
        self.zona = zona
        self.cerrado = False
        self.mostrado = False
        DialogoFalso.instancias.append(self)

    def show(self):
        self.mostrado = True

    def raise_(self):
        pass

    def close(self):
        self.cerrado = True

    def isVisible(self):
        return self.mostrado and not self.cerrado


class CamaraConImagen(CamaraFalsa):
    def capturar_snapshot(self):
        return np.zeros((4, 4, 3), dtype=np.uint8)


@pytest.fixture
def ctx(construir_controlador, monkeypatch):
    DialogoFalso.instancias = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.ZonaAmpliadaDialog", DialogoFalso)
    controlador, vista = construir_controlador()
    controlador.hilos_camara["Patio"] = CamaraFalsa()
    controlador.camaras_por_zona["Patio"] = {"TipoConexion": "USB", "Marca": "x", "UrlConexion": "0"}
    saltos = []
    entorno = EntornoMonitoreo(controlador, ir_a_dashboard=lambda: saltos.append("dashboard"))
    return type("Ctx", (), dict(c=controlador, v=vista, e=entorno, saltos=saltos))


def test_zoom_cambia_el_factor_y_devuelve_el_texto_del_controlador(ctx):
    assert ctx.e.zoom("Patio", "zoom_in") == "Zoom en Patio ajustado a x1.5"
    assert ctx.c.factor_zoom["Patio"] == 1.5
    assert ctx.e.zoom("Patio", "zoom_out") == "Zoom en Patio ajustado a x1.0"
    ctx.e.zoom("Patio", "zoom_in")
    ctx.e.zoom("Patio", "zoom_in")
    assert ctx.e.zoom("Patio", "zoom_reset") == "Zoom en Patio ajustado a x1.0"
    assert ctx.c.factor_zoom["Patio"] == 1.0


def test_mover_una_camara_usb_dice_que_no_soporta_ptz_sin_lanzar_hilos(ctx):
    texto = ctx.e.mover("Patio", "derecha")

    assert "no soporta movimiento PTZ" in texto
    assert ctx.c._hilos_ptz_activos == []


def test_ampliar_abre_el_dialogo_de_la_zona(ctx):
    assert ctx.e.ampliar("Patio") == "Ampliando Patio"

    assert ctx.c.dialogos_ampliados["Patio"].mostrado


def test_vista_general_cierra_las_ventanas_ampliadas_vuelve_al_dashboard_y_no_toca_el_zoom(ctx):
    ctx.e.ampliar("Patio")
    ctx.e.zoom("Patio", "zoom_in")

    assert ctx.e.vista_general() == "Mostrando la vista general"

    assert [d.cerrado for d in DialogoFalso.instancias] == [True]
    assert ctx.saltos == ["dashboard"]
    assert ctx.c.factor_zoom["Patio"] == 1.5


def test_capturar_informa_si_se_guardo_o_no(ctx, monkeypatch):
    monkeypatch.setattr(ctx.c, "capturar_evidencia", lambda zona: True)
    assert ctx.e.capturar("Patio") == "Evidencia capturada en Patio"

    monkeypatch.setattr(ctx.c, "capturar_evidencia", lambda zona: False)
    assert ctx.e.capturar("Patio") == "No pude capturar: no hay imagen en Patio"


def test_capturar_evidencia_devuelve_false_sin_imagen_y_true_al_guardar(ctx, monkeypatch):
    ctx.c.zonas_por_nombre["Patio"] = {"IdZona": 3}
    assert ctx.c.capturar_evidencia("Patio") is False          # el CamaraFalsa no tiene imagen
    assert ctx.c.capturar_evidencia("Inexistente") is False

    ctx.c.hilos_camara["Patio"] = CamaraConImagen()
    guardadas = []
    monkeypatch.setattr("app.controllers.monitoreo_controller.cv2.imwrite", lambda ruta, frame: guardadas.append(ruta))
    monkeypatch.setattr("app.controllers.monitoreo_controller.firmar_archivo", lambda ruta: "a" * 64)
    monkeypatch.setattr("app.controllers.monitoreo_controller.evidencia_model.crear", lambda *a, **k: 1)

    assert ctx.c.capturar_evidencia("Patio") is True
    assert len(guardadas) == 1


def test_amenaza_apaga_y_enciende_y_avisa_si_ya_estaba(ctx):
    assert ctx.c.deteccion_amenaza_activa is True

    assert ctx.e.amenaza(False) == "Detección de amenazas apagada"
    assert ctx.c.detector_amenaza is None and ctx.c.deteccion_amenaza_activa is False
    assert ctx.v.deteccion_amenaza_marcada == [False]

    assert ctx.e.amenaza(False) == "La detección de amenazas ya estaba apagada"
    assert ctx.v.deteccion_amenaza_marcada == [False]           # no se vuelve a tocar

    assert ctx.e.amenaza(True) == "Detección de amenazas activada"
    assert ctx.c.deteccion_amenaza_activa is True
    assert ctx.e.amenaza(True) == "La detección de amenazas ya estaba activa"


def test_zonas_con_camara_son_las_de_los_hilos(ctx):
    assert ctx.e.zonas_con_camara() == ["Patio"]


# ---------------- Fase 2: estado, fatiga, turnos, atender, verificar y pantallas ----------------

import hashlib
from datetime import datetime, timedelta

from app.jarvis.acciones import MENSAJE_NADA_QUE_ATENDER
from conftest import NavegadorFalso, RelojFalso, TurnosFalso


@pytest.fixture
def amp(construir_controlador, monkeypatch):
    reloj = RelojFalso()
    navegador, turnos = NavegadorFalso(), TurnosFalso()
    controlador, vista = construir_controlador(ahora=reloj, navegador=navegador, turnos=turnos)
    controlador.hilos_camara.update({"Patio": CamaraFalsa(), "Ingreso": CamaraFalsa(), "Pasillo": CamaraFalsa()})
    entorno = controlador.entorno
    return type("Amp", (), dict(c=controlador, v=vista, e=entorno, reloj=reloj, nav=navegador, turnos=turnos))


def test_reconectar_llama_al_hilo_o_dice_que_no_hay_camara(amp):
    assert amp.e.reconectar("Patio") == "Reconexión solicitada para Patio"
    assert amp.c.hilos_camara["Patio"].reconexiones == 1
    assert amp.e.reconectar("Estacionamiento") == "No hay cámara activa en Estacionamiento"


def test_confirmar_fatiga_solo_con_una_solicitud_activa_Review_Focus_2(amp, monkeypatch):
    confirmadas = []
    monkeypatch.setattr(amp.c.fatiga, "confirmar", lambda: confirmadas.append(1))
    monkeypatch.setattr(type(amp.c.fatiga), "solicitud_activa", property(lambda self: False))

    assert amp.e.confirmar_fatiga() == "No hay ninguna solicitud de atención pendiente."
    assert confirmadas == []

    monkeypatch.setattr(type(amp.c.fatiga), "solicitud_activa", property(lambda self: True))
    assert amp.e.confirmar_fatiga() == "Gracias, confirmado."
    assert confirmadas == [1]


def test_estado_de_camaras(amp):
    assert amp.e.estado_camaras() == "Conectando: Patio, Ingreso, Pasillo."
    amp.c.estado_por_zona.update({"Patio": "sin_senal", "Ingreso": "sabotaje", "Pasillo": "conectada"})
    assert amp.e.estado_camaras() == "Cámaras caídas: Patio. Posible sabotaje en: Ingreso."
    amp.c.estado_por_zona.update({"Patio": "conectada", "Ingreso": "conectada"})
    assert amp.e.estado_camaras() == "Todas las cámaras están conectadas."
    amp.c.hilos_camara.clear()
    assert amp.e.estado_camaras() == "No hay cámaras activas."


def test_el_controlador_guarda_el_estado_de_cada_zona(amp):
    amp.c._on_estado("Patio", "sin_senal")

    assert amp.c.estado_por_zona == {"Patio": "sin_senal"}


def test_estado_del_turno(amp):
    assert amp.e.estado_turno() == "No hay un turno abierto."
    amp.turnos.fecha_inicio_actual = amp.reloj.t - timedelta(minutes=83)
    assert amp.e.estado_turno() == "Llevas 1 h 23 min de turno."
    amp.turnos.fecha_inicio_actual = amp.reloj.t - timedelta(minutes=5)
    assert amp.e.estado_turno() == "Llevas 5 min de turno."


def test_abrir_y_cerrar_turno(amp):
    assert amp.e.cerrar_turno() == "No hay un turno abierto." and amp.turnos.llamadas == []
    assert amp.e.abrir_turno() == "Turno abierto." and amp.turnos.llamadas == ["abrir"]
    amp.turnos.id_turno_actual = 7
    assert amp.e.abrir_turno() == "Ya hay un turno abierto." and amp.turnos.llamadas == ["abrir"]
    assert amp.e.cerrar_turno() == "Turno cerrado." and amp.turnos.llamadas == ["abrir", "cerrar"]


def test_abrir_pantalla_delega_o_se_disculpa(amp, construir_controlador):
    assert amp.e.abrir_pantalla("incidencias", {"zona": "Patio"}) == ("Abriendo incidencias.", False)
    assert amp.nav.abiertas == [("incidencias", {"zona": "Patio"})]
    sin_navegador, _ = construir_controlador()
    assert sin_navegador.entorno.abrir_pantalla("incidencias", {}) == ("No puedo abrir pantallas aquí.", False)


def test_incidencias_atendibles_pide_al_modelo_sin_panico_ni_amenaza_Review_Focus_1(amp, monkeypatch):
    pedidas = []
    filas = [{"IdIncidencia": 1, "Tipo": "Sabotaje"}, {"IdIncidencia": 2, "Tipo": "Panico"},
             {"IdIncidencia": 3, "Tipo": "amenaza"}]
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or filas)

    resultado = amp.e.incidencias_atendibles({"zona": "Patio", "tipo": "Sabotaje", "minutos": 60})

    assert resultado == [{"IdIncidencia": 1, "Tipo": "Sabotaje"}]            # el modelo falso devolvio Panico: se descarta
    assert pedidas == [{"zona": "Patio", "tipo": "Sabotaje", "desde": amp.reloj.t - timedelta(minutes=60),
                        "atendida": False, "excluir_tipos": ("Panico", "Amenaza"), "limite": 51}]


def test_incidencias_atendibles_sin_filtros_solo_pide_lo_basico(amp, monkeypatch):
    pedidas = []
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or [])

    amp.e.incidencias_atendibles({"alcance": "todas"})

    assert pedidas == [{"atendida": False, "excluir_tipos": ("Panico", "Amenaza"), "limite": 51}]


@pytest.mark.parametrize("devueltos, esperado", [
    ([1, 2, 3], "Atendí 3 incidencias."), ([1], "Atendí 1 incidencia."),
    ([1, 2], "Atendí 2 de 3: las demás ya estaban atendidas."), ([], MENSAJE_NADA_QUE_ATENDER),
])
def test_atender_incidencias_informa_lo_que_de_verdad_se_atendio(amp, monkeypatch, devueltos, esperado):
    monkeypatch.setattr("app.models.incidencia_model.atender_varias", lambda ids: devueltos)

    ids = [1, 2, 3] if esperado != "Atendí 1 incidencia." else [1]
    assert amp.e.atender_incidencias(ids) == esperado


def test_atender_sin_ids_no_toca_el_modelo(amp, monkeypatch):
    monkeypatch.setattr("app.models.incidencia_model.atender_varias",
                        lambda ids: pytest.fail("no debia llamarse"))

    assert amp.e.atender_incidencias([]) == MENSAJE_NADA_QUE_ATENDER


@pytest.mark.parametrize("fila, estado, texto, sensible", [
    (None, None, "No existe la evidencia 5.", False),
    ({"RutaArchivo": "C:/ev/manual_x.jpg", "HashSHA256": "a"}, "integra",
     "La evidencia 5 está íntegra: la firma SHA-256 coincide.", False),
    ({"RutaArchivo": "C:/ev/manual_x.jpg", "HashSHA256": "a"}, "alterada",
     "ATENCIÓN: la evidencia 5 fue alterada o reemplazada: la firma SHA-256 no coincide.", False),
    ({"RutaArchivo": "C:/ev/manual_x.jpg", "HashSHA256": "a"}, "no_encontrado",
     "No encuentro el archivo de la evidencia 5; no puedo verificarla.", False),
    ({"RutaArchivo": "C:/ev/manual_x.jpg", "HashSHA256": "a"}, "ilegible",
     "No pude leer el archivo de la evidencia 5.", False),
    ({"RutaArchivo": "C:/ev/panico_x.jpg", "HashSHA256": "a"}, "integra",
     "La evidencia 5 está íntegra: la firma SHA-256 coincide.", True),
    ({"RutaArchivo": "C:/ev/amenaza_x.jpg", "HashSHA256": "a"}, "alterada",
     "ATENCIÓN: la evidencia 5 fue alterada o reemplazada: la firma SHA-256 no coincide.", True),
])
def test_verificar_evidencia(amp, monkeypatch, fila, estado, texto, sensible):
    monkeypatch.setattr("app.models.evidencia_model.obtener", lambda i: fila)
    monkeypatch.setattr("app.services.hash_service.verificar_archivo", lambda ruta, hash_: estado)

    assert amp.e.verificar_evidencia(5) == (texto, sensible)


def test_verificar_una_evidencia_real_en_disco(amp, monkeypatch, tmp_path):
    ruta = tmp_path / "panico_1.jpg"
    ruta.write_bytes(b"foto")
    firma = hashlib.sha256(b"foto").hexdigest()
    monkeypatch.setattr("app.models.evidencia_model.obtener",
                        lambda i: {"RutaArchivo": str(ruta), "HashSHA256": firma})

    assert amp.e.verificar_evidencia(1)[0].startswith("La evidencia 1 está íntegra")
    ruta.write_bytes(b"otra")
    assert amp.e.verificar_evidencia(1)[0].startswith("ATENCIÓN")


@pytest.mark.parametrize("filtros, sensible", [
    ({"tipo": "Panico"}, True), ({"tipo": "Amenaza", "zona": "Patio"}, True), ({"tipo": "Sabotaje"}, False),
    ({"solo_sin_atender": True}, False), ({}, False),
])
def test_abrir_pantalla_filtrada_por_panico_o_amenaza_es_sensible_Review_final_C1(amp, filtros, sensible):
    assert amp.e.abrir_pantalla("incidencias", filtros)[1] is sensible


def test_turno_abierto_refleja_al_controlador_de_turnos(amp):
    assert amp.e.turno_abierto() is False
    amp.turnos.id_turno_actual = 7
    assert amp.e.turno_abierto() is True


def test_turno_abierto_sin_controlador_de_turnos_es_desconocido(construir_controlador):
    sin_turnos, _ = construir_controlador()

    assert sin_turnos.entorno.turno_abierto() is None


# ---------------- pendientes ----------------

def test_estado_de_la_camara_de_una_zona(amp):
    amp.c.estado_por_zona.update({"Patio": "sin_senal", "Ingreso": "sabotaje", "Pasillo": "conectada"})

    assert amp.e.estado_camaras("Patio") == "La cámara de Patio está caída."
    assert amp.e.estado_camaras("Ingreso") == "La cámara de Ingreso reportó un posible sabotaje."
    assert amp.e.estado_camaras("Pasillo") == "La cámara de Pasillo está conectada."
    assert amp.e.estado_camaras("Estacionamiento") == "No hay cámara activa en Estacionamiento."
    amp.c.estado_por_zona.clear()
    assert amp.e.estado_camaras("Patio") == "La cámara de Patio se está conectando."


def test_incidencias_atendibles_pide_solo_una_mas_que_el_tope_para_saber_si_hay_demasiadas(amp, monkeypatch):
    pedidas = []
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or [])

    amp.e.incidencias_atendibles({})

    assert pedidas[0]["limite"] == 51


@pytest.mark.parametrize("tipo", [" Amenaza ", "\tPanico\n", " pánico", "AMENAZA  "])
def test_el_filtro_defensivo_ignora_espacios_alrededor_del_tipo(amp, monkeypatch, tipo):
    monkeypatch.setattr("app.models.incidencia_model.listar",
                        lambda **kw: [{"IdIncidencia": 1, "Tipo": tipo}, {"IdIncidencia": 2, "Tipo": "Sabotaje"}])

    assert [f["IdIncidencia"] for f in amp.e.incidencias_atendibles({})] == [2]


def test_incidencias_atendibles_con_ids_pide_lo_sin_atender_y_devuelve_solo_esos_sin_panico_ni_amenaza(amp, monkeypatch):
    pedidas = []
    filas = [{"IdIncidencia": 9, "Tipo": "Sabotaje"}, {"IdIncidencia": 7, "Tipo": "Fatiga"},
             {"IdIncidencia": 3, "Tipo": "Panico"}, {"IdIncidencia": 2, "Tipo": "Amenaza"},
             {"IdIncidencia": 1, "Tipo": "Sabotaje"}]
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or filas)

    resultado = amp.e.incidencias_atendibles({"ids": [3, 9, 2], "alcance": "una"})

    assert [f["IdIncidencia"] for f in resultado] == [9]                 # el 3 y el 2 son Panico/Amenaza; el 7 y el 1 no se pidieron
    assert pedidas == [{"atendida": False, "excluir_tipos": ("Panico", "Amenaza"), "limite": 500}]


def test_incidencias_atendibles_con_ids_vacios_no_devuelve_nada(amp, monkeypatch):
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: [{"IdIncidencia": 1, "Tipo": "Sabotaje"}])

    assert amp.e.incidencias_atendibles({"ids": []}) == []


# ---------------- Fase 3, Tarea 7: silencio, pendientes y estado de camaras ----------------

def test_silenciar_calla_la_voz_marca_la_casilla_y_dice_el_texto_exacto(amp):
    assert amp.e.silenciar(True) == "Voz silenciada; sigo respondiendo en pantalla."
    assert amp.c.voz.silenciado is True and amp.v.silencio_marcado == [True]

    assert amp.e.silenciar(False) == "Voz activada."
    assert amp.c.voz.silenciado is False and amp.v.silencio_marcado == [True, False]


def test_incidencias_pendientes_pide_lo_sin_atender_desde_el_inicio_del_turno_sin_excluir_tipos(amp, monkeypatch):
    from datetime import datetime

    pedidas = []
    filas = [{"IdIncidencia": 3, "Tipo": "Panico"}, {"IdIncidencia": 9, "Tipo": "Sabotaje"}]
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or filas)
    inicio = datetime(2026, 11, 27, 8, 0)
    amp.turnos.fecha_inicio_actual = inicio
    amp.e._turnos = amp.turnos

    resultado = amp.e.incidencias_pendientes()

    assert resultado == filas                                          # es una LECTURA: incluye pánico y amenaza
    assert pedidas == [{"atendida": False, "desde": inicio}]


def test_incidencias_pendientes_sin_turno_mira_las_ultimas_8_horas(amp, monkeypatch):
    from datetime import timedelta

    pedidas = []
    monkeypatch.setattr("app.models.incidencia_model.listar", lambda **kw: pedidas.append(kw) or [])

    amp.e.incidencias_pendientes()

    assert pedidas == [{"atendida": False, "desde": amp.reloj.t - timedelta(hours=8)}]


def test_estado_de_camaras_copia_solo_las_zonas_con_hilo_y_estado_conocido(amp):
    amp.c.estado_por_zona.update({"Patio": "sin_senal", "Ingreso": "conectada", "Bodega": "sin_senal"})

    estado = amp.e.estado_de_camaras()

    assert estado == {"Patio": "sin_senal", "Ingreso": "conectada"}
    estado["Patio"] = "otra"
    assert amp.c.estado_por_zona["Patio"] == "sin_senal"


def test_abrir_incidencias_le_pasa_las_filas_cargadas_al_contexto_de_jarvis(amp):
    amp.nav.filas = [{"IdIncidencia": 4, "Zona": "Patio", "Tipo": "Sabotaje", "FechaHora": "x"}]

    amp.e.abrir_pantalla("incidencias", {"zona": "Patio"})

    assert [f["IdIncidencia"] for f in amp.c.jarvis.contexto.incidencias] == [4]


def test_abrir_otra_pantalla_no_toca_el_contexto(amp):
    amp.nav.filas = [{"IdIncidencia": 4}]

    amp.e.abrir_pantalla("evidencias", {})

    assert amp.c.jarvis.contexto.incidencias == ()


def test_un_navegador_sin_filas_no_rompe_abrir_pantalla(amp):
    import types

    amp.e._navegador = types.SimpleNamespace(abrir=lambda pantalla, filtros: "Abriendo.")

    assert amp.e.abrir_pantalla("incidencias", {}) == ("Abriendo.", False)


# ---------------- Tanda 2, Tarea 4: Telegram (prueba y evidencia) ----------------

FOTO = {"IdEvidencia": 12, "Zona": "Patio", "TipoArchivo": "Foto", "RutaArchivo": "evidencias/sabotaje_patio.jpg",
        "HashSHA256": "a" * 64, "FechaCaptura": "2026-11-28 11:20:33", "TipoIncidencia": "Sabotaje"}


@pytest.fixture
def tg(amp, monkeypatch):
    """Telegram, evidencia_model y hash_service falsos: ni red, ni BD, ni archivos."""
    estado = {"envios": [], "listados": [], "obtenidas": [], "verificadas": [], "filas": [FOTO], "estado_hash": "integra",
              "configurado": True}
    monkeypatch.setattr("app.controllers.entorno_monitoreo.telegram_service.configurado", lambda: estado["configurado"])
    monkeypatch.setattr("app.controllers.entorno_monitoreo.telegram_service.enviar_mensaje_async",
                        lambda texto, al_terminar=None: estado["envios"].append(("mensaje", texto, al_terminar)))
    monkeypatch.setattr("app.controllers.entorno_monitoreo.telegram_service.enviar_foto_async",
                        lambda ruta, caption, al_terminar=None: estado["envios"].append(("foto", ruta, caption, al_terminar)))

    def listar(**kw):
        estado["listados"].append(kw)
        return list(estado["filas"])

    def obtener(i):
        estado["obtenidas"].append(i)
        return next((f for f in estado["filas"] if f["IdEvidencia"] == i), None)

    def verificar(ruta, hash_):
        estado["verificadas"].append((ruta, hash_))
        return estado["estado_hash"]

    monkeypatch.setattr("app.controllers.entorno_monitoreo.evidencia_model.listar", listar)
    monkeypatch.setattr("app.controllers.entorno_monitoreo.evidencia_model.obtener", obtener)
    monkeypatch.setattr("app.controllers.entorno_monitoreo.hash_service.verificar_archivo", verificar)
    amp.t = estado
    return amp


def test_telegram_listo_refleja_si_esta_configurado(tg):
    assert tg.e.telegram_listo() is True
    tg.t["configurado"] = False
    assert tg.e.telegram_listo() is False


def test_la_ultima_evidencia_de_una_zona_pide_una_sola_foto_y_se_verifica(tg):
    r = tg.e.evidencia_para_telegram("Patio", None)

    assert tg.t["listados"] == [{"limite": 1, "zona": "Patio", "tipo_archivo": "Foto"}]
    assert tg.t["verificadas"] == [("evidencias/sabotaje_patio.jpg", "a" * 64)]
    assert r == {"id": 12, "zona": "Patio", "tipo": "Sabotaje", "fecha": "2026-11-28 11:20", "sensible": False}


def test_la_ultima_evidencia_sin_zona_no_filtra_por_zona(tg):
    tg.e.evidencia_para_telegram(None, None)

    assert tg.t["listados"] == [{"limite": 1, "zona": None, "tipo_archivo": "Foto"}]


def test_una_evidencia_de_panico_se_marca_sensible(tg):
    tg.t["filas"] = [dict(FOTO, TipoIncidencia="Panico")]

    assert tg.e.evidencia_para_telegram("Patio", None)["sensible"] is True
    tg.t["filas"] = [dict(FOTO, TipoIncidencia=None, RutaArchivo="evidencias/amenaza_patio.jpg")]
    assert tg.e.evidencia_para_telegram("Patio", None)["sensible"] is True      # por el prefijo del archivo


def test_sin_evidencias_dice_donde_no_hay(tg):
    tg.t["filas"] = []

    assert tg.e.evidencia_para_telegram("Patio", None) == "No hay evidencias en Patio."
    assert tg.e.evidencia_para_telegram(None, None) == "No hay evidencias."


def test_por_numero_usa_obtener_y_dice_si_no_existe(tg):
    assert tg.e.evidencia_para_telegram(None, 12)["id"] == 12
    assert tg.t["obtenidas"] == [12] and tg.t["listados"] == []
    assert tg.e.evidencia_para_telegram(None, 5) == "No existe la evidencia 5."


def test_un_video_no_se_envia(tg):
    tg.t["filas"] = [dict(FOTO, IdEvidencia=7, TipoArchivo="Video")]

    assert tg.e.evidencia_para_telegram(None, 7) == "La evidencia 7 es un video; solo envío fotos."
    assert tg.t["verificadas"] == []


@pytest.mark.parametrize("estado, fragmento", [
    ("alterada", "no la envío"), ("no_encontrado", "No encuentro el archivo"), ("ilegible", "No pude leer"),
])
def test_una_evidencia_alterada_ausente_o_ilegible_no_se_envia_y_dice_por_que(tg, estado, fragmento):
    tg.t["estado_hash"] = estado

    r = tg.e.evidencia_para_telegram("Patio", None)

    assert isinstance(r, str) and "12" in r and fragmento in r


def test_enviar_la_prueba_llama_al_servicio_con_el_puente_y_no_afirma_que_se_envio(tg):
    texto = tg.e.enviar_prueba_telegram()

    from app.services import telegram_service

    tipo, mensaje, callback = tg.t["envios"][0]
    assert tipo == "mensaje" and mensaje == telegram_service.MENSAJE_PRUEBA
    callback(False, "sin red")                                   # es el puente de la bitacora, no un callback cualquiera
    assert "[TELEGRAM] sin red" in tg.v.eventos
    assert texto.startswith("Enviando") and "enviado" not in texto.lower()


def test_el_resultado_del_envio_llega_a_la_bitacora(tg):
    tg.e.enviar_prueba_telegram()
    callback = tg.t["envios"][0][2]

    callback(True, "Mensaje de prueba enviado.")

    assert "[TELEGRAM] Mensaje de prueba enviado." in tg.v.eventos


def test_enviar_la_evidencia_relee_la_fila_la_verifica_otra_vez_y_manda_la_foto_con_su_firma(tg):
    texto = tg.e.enviar_evidencia_telegram(12)

    tipo, ruta, caption, callback = tg.t["envios"][0]
    assert tipo == "foto" and ruta == "evidencias/sabotaje_patio.jpg"
    callback(True, "Alerta enviada a Telegram.")
    assert "[TELEGRAM] Evidencia 12 enviada a Telegram." in tg.v.eventos          # el texto es de la evidencia, no 'alerta'
    assert "Patio" in caption and "2026-11-28 11:20" in caption and "SHA-256: " + "a" * 64 in caption
    assert tg.t["obtenidas"] == [12] and len(tg.t["verificadas"]) == 1
    assert texto.startswith("Enviando") and "enviada" not in texto.lower()


def test_enviar_la_evidencia_que_se_altero_tras_la_propuesta_no_envia_nada(tg):
    tg.t["estado_hash"] = "alterada"

    with pytest.raises(Rechazo, match="no la envío"):
        tg.e.enviar_evidencia_telegram(12)

    assert tg.t["envios"] == []


def test_enviar_una_evidencia_que_ya_no_existe_no_llama_al_servicio(tg):
    with pytest.raises(Rechazo, match="No existe la evidencia 99."):
        tg.e.enviar_evidencia_telegram(99)

    assert tg.t["envios"] == []


def test_el_boton_probar_de_la_pestana_telegram_sigue_enviando_el_mismo_texto(monkeypatch):
    from PySide6.QtCore import QObject, Signal

    from app.controllers.telegram_controller import TelegramController
    from app.services import telegram_service

    class VistaTelegram(QObject):
        guardar_solicitado = Signal(dict)
        probar_solicitado = Signal()
        generar_qr_solicitado = Signal(str)

        def __init__(self):
            super().__init__()
            self.eventos = []

        def cargar_config(self, cfg):
            pass

        def registrar_evento(self, texto):
            self.eventos.append(texto)

    enviados = []
    monkeypatch.setattr(telegram_service, "cargar_config", lambda: {"bot_token": "", "chat_id": "", "bot_username": ""})
    monkeypatch.setattr(telegram_service, "enviar_mensaje_async", lambda texto, al_terminar=None: enviados.append(texto))
    vista = VistaTelegram()
    controlador = TelegramController(vista)       # (referencia viva: la senal no la retiene)

    vista.probar_solicitado.emit()

    assert enviados == [telegram_service.MENSAJE_PRUEBA] and controlador.view is vista
    assert telegram_service.MENSAJE_PRUEBA.startswith("Prueba desde CAM - Centro de Monitoreo Inteligente.")


def test_de_punta_a_punta_la_prueba_solo_sale_tras_el_si_y_su_resultado_llega_a_la_bitacora(tg):
    tg.v.comando_manual_enviado.emit("manda una prueba a telegram")

    assert tg.t["envios"] == []                                   # solo hay una pendiente
    tg.v.comando_manual_enviado.emit("sí")

    assert [e[0] for e in tg.t["envios"]] == ["mensaje"]
    tg.t["envios"][0][2](True, "Mensaje de prueba enviado.")
    assert "[TELEGRAM] Mensaje de prueba enviado." in tg.v.eventos


def test_de_punta_a_punta_sin_telegram_configurado_no_hay_pendiente(tg):
    tg.t["configurado"] = False

    tg.v.comando_manual_enviado.emit("manda una prueba a telegram")
    tg.v.comando_manual_enviado.emit("sí")

    assert tg.t["envios"] == [] and tg.c.jarvis.pendiente() is None


# ---------------- Tanda 2, Tarea 5: generar el reporte (en un hilo aparte: el PDF tarda varios segundos) ----------------

@pytest.fixture
def rep(amp, monkeypatch, tmp_path):
    from app.controllers import entorno_monitoreo

    estado = {"datos": [], "pdf": [], "falla_datos": None, "falla_pdf": None, "pendientes": []}

    def datos(minutos, ahora):
        estado["datos"].append((minutos, ahora))
        if estado["falla_datos"]:
            raise estado["falla_datos"]
        return {"total": 0}

    def pdf(d, carpeta, ahora):
        estado["pdf"].append((d, carpeta, ahora))
        if estado["falla_pdf"]:
            raise estado["falla_pdf"]
        return os.path.join(carpeta, "reporte_20261127_120000.pdf")

    monkeypatch.setattr(entorno_monitoreo, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(entorno_monitoreo.reporte_service, "datos_del_reporte", datos)
    monkeypatch.setattr(entorno_monitoreo.reporte_service, "generar_pdf", pdf)
    # el hilo se sustituye: la tarea queda en `pendientes` y el test decide cuando corre (`correr()`)
    monkeypatch.setattr(amp.e, "_en_segundo_plano", lambda tarea: estado["pendientes"].append(tarea))
    amp.r = estado
    amp.base = str(tmp_path)
    amp.correr = lambda: [t() for t in estado["pendientes"]] and estado["pendientes"].clear()
    return amp


def test_generar_reporte_vuelve_al_instante_sin_hacer_el_trabajo_en_el_hilo_de_la_ui(rep):
    texto = rep.e.generar_reporte(None)

    assert texto.startswith("Generando el reporte") and "guardado" not in texto.lower()
    assert rep.r["datos"] == [] and rep.r["pdf"] == [] and len(rep.r["pendientes"]) == 1


def test_el_reporte_se_guarda_en_la_carpeta_reportes_y_el_resultado_llega_a_la_bitacora(rep):
    rep.e.generar_reporte(None)
    rep.correr()

    assert rep.r["datos"] == [(None, rep.reloj())] and rep.r["pdf"][0][1] == os.path.join(rep.base, "reportes")
    assert rep.r["pdf"][0][2] == rep.reloj()
    assert f"[REPORTE] Reporte guardado: reportes{os.sep}reporte_20261127_120000.pdf" in rep.v.eventos


def test_generar_reporte_pasa_la_ventana(rep):
    rep.e.generar_reporte(180)
    rep.correr()

    assert rep.r["datos"][0][0] == 180


def test_un_fallo_de_disco_se_informa_en_la_bitacora_sin_propagar(rep):
    rep.r["falla_pdf"] = OSError("disco lleno")
    rep.e.generar_reporte(None)

    rep.correr()

    assert "[REPORTE] No pude guardar el reporte: disco lleno" in rep.v.eventos


def test_un_fallo_de_la_bd_se_informa_en_la_bitacora_sin_propagar(rep):
    rep.r["falla_datos"] = RuntimeError("sin conexion")
    rep.e.generar_reporte(None)

    rep.correr()

    assert any(e.startswith("[REPORTE] No pude leer las incidencias para el reporte") and "sin conexion" in e
               for e in rep.v.eventos)
    assert rep.r["pdf"] == []


def test_la_voz_no_lee_el_error_tecnico_porque_el_resultado_solo_va_a_la_bitacora(rep):
    rep.r["falla_pdf"] = OSError("C:\\ruta\\larga\\sin\\permiso")

    assert "ruta" not in rep.e.generar_reporte(None)


def test_el_hilo_real_corre_la_tarea_fuera_del_hilo_de_la_ui(amp):
    import threading

    hilos = []
    hecho = threading.Event()

    def tarea():
        hilos.append(threading.current_thread())
        hecho.set()

    amp.e._en_segundo_plano(tarea)

    assert hecho.wait(5) and hilos[0] is not threading.current_thread() and hilos[0].daemon is True


def test_de_punta_a_punta_la_orden_de_texto_genera_el_reporte_sin_pendiente(rep):
    rep.v.comando_manual_enviado.emit("genera el reporte de hoy")
    assert rep.c.jarvis.pendiente() is None and len(rep.r["pendientes"]) == 1

    rep.correr()

    assert len(rep.r["pdf"]) == 1 and any("Reporte guardado" in e for e in rep.v.eventos)
