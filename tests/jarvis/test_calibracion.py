import json
import os

import pytest

from app.jarvis import calibracion
from app.jarvis.calibracion import (MINIMO_COINCIDENCIAS, REPETICIONES, calcular_alias, cargar_alias,
                                    guardar_alias)
from app.jarvis.normalizador import VERBOS_CONOCIDOS

MEDIDO = [["ya Hardy", "jarvis"], ["Ya hardy", "Harvey"], ["jarvis"], ["ya  hardy!"], ["hola"]]


def test_constantes_del_plan():
    assert (REPETICIONES, MINIMO_COINCIDENCIAS) == (5, 2)


def test_verbos_conocidos_incluye_formas_e_infinitivos():
    assert {"acerca", "acercar", "toma", "tomar", "haz", "hacer"} <= VERBOS_CONOCIDOS
    assert "patio" not in VERBOS_CONOCIDOS


# ---------------- calcular_alias ----------------

def test_con_los_datos_medidos_el_alias_es_ya_hardy():
    assert calcular_alias(MEDIDO) == ["ya hardy"]


def test_lo_que_ya_esta_en_la_base_no_se_devuelve():
    assert calcular_alias([["jarvis"], ["Charles"], ["Yarvis"]]) == []


@pytest.mark.parametrize("palabra", ["toma", "acerca", "patio", "ingreso", "si", "no", "el", "de", "foto"])
def test_nunca_devuelve_palabras_comunes_de_comando_zonas_o_confirmaciones_Review_Focus_4(palabra):
    repeticiones = [[palabra]] * REPETICIONES

    assert calcular_alias(repeticiones) == []


@pytest.mark.parametrize("frase", ["toma una foto", "el patio", "a b c d", "uno dos tres cuatro", "x", "  ", "!!!", ""])
def test_frases_largas_de_una_letra_vacias_o_con_palabras_reservadas_se_rechazan(frase):
    assert calcular_alias([[frase]] * REPETICIONES) == []


@pytest.mark.parametrize("palabra", ["ya", "bueno", "ok", "pues", "eh", "ah", "ahora", "claro", "listo", "perfecto",
                                     "hey", "oiga", "vale", "bien", "gracias"])
def test_una_palabra_suelta_comun_nunca_es_alias_ni_siquiera_si_se_repite_Review_final_I3(palabra):
    """'ya' dentro de 'ya hardy' es lo medido; 'ya' SOLO activaria a Jarvis en cualquier charla ('ya me voy')
    y 'ya si' confirmaria acciones pendientes."""
    assert calcular_alias([[palabra]] * REPETICIONES) == []


def test_una_palabra_suelta_demasiado_corta_se_rechaza_pero_una_frase_con_ya_se_acepta():
    assert calcular_alias([["abc"], ["abc"]]) == []
    assert calcular_alias([["ya hardy"], ["ya hardy"]]) == ["ya hardy"]


def test_cargar_descarta_palabras_sueltas_comunes_guardadas_a_mano(tmp_path):
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps({"alias": ["ya", "bueno", "ok", "ya hardy"]}), encoding="utf-8")

    assert cargar_alias(str(ruta)) == ["ya hardy"]


def test_una_palabra_reservada_dentro_de_una_frase_la_rechaza():
    assert calcular_alias([["ya patio"]] * REPETICIONES) == []


def test_repeticiones_vacias_dan_lista_vacia():
    assert calcular_alias([]) == []
    assert calcular_alias([[], [], []]) == []


def test_un_elemento_repetido_dentro_de_una_misma_repeticion_cuenta_una_vez():
    assert calcular_alias([["ya hardy", "Ya Hardy", "ya hardy"], ["otra cosa tonta"], []]) == []


def test_se_necesitan_al_menos_dos_repeticiones_distintas():
    assert calcular_alias([["ya hardy"], ["hola"]]) == []
    assert calcular_alias([["ya hardy"], ["ya hardy"]]) == ["ya hardy"]


def test_se_ordena_por_frecuencia_y_luego_alfabeticamente():
    repeticiones = [["zeta uno", "ya hardy"], ["zeta uno", "ya hardy"], ["ya hardy", "alfa uno"], ["alfa uno"],
                    ["zeta uno"]]

    assert calcular_alias(repeticiones) == ["ya hardy", "zeta uno", "alfa uno"]


def test_normaliza_tildes_mayusculas_y_puntuacion():
    assert calcular_alias([["Yá HARDY."], ["ya, hardy"]]) == ["ya hardy"]


# ---------------- guardar / cargar ----------------

def test_ida_y_vuelta(tmp_path):
    ruta = tmp_path / "jarvis_config.json"

    guardar_alias(["ya hardy", "yar bis"], str(ruta))

    assert cargar_alias(str(ruta)) == ["ya hardy", "yar bis"]


def test_archivo_inexistente_da_lista_vacia(tmp_path):
    assert cargar_alias(str(tmp_path / "no_existe.json")) == []


@pytest.mark.parametrize("contenido", ["{no es json", "", '{"alias": "x"}', "[1, 2]", "null", '{"alias": null}',
                                       '{"otra": ["ya hardy"]}', '"texto"'])
def test_json_corrupto_o_de_otra_forma_da_lista_vacia(tmp_path, contenido):
    ruta = tmp_path / "c.json"
    ruta.write_text(contenido, encoding="utf-8")

    assert cargar_alias(str(ruta)) == []


def test_cargar_descarta_alias_hostiles_guardados_a_mano(tmp_path):
    ruta = tmp_path / "c.json"
    hostiles = ["", "  ", "toma", "patio", "si", "uno dos tres cuatro", 5, None, ["ya hardy"], "x", "toma una foto"]
    ruta.write_text(json.dumps({"alias": hostiles + ["Ya  Hardy", "ya hardy"]}), encoding="utf-8")

    assert cargar_alias(str(ruta)) == ["ya hardy"]


def test_guardar_no_deja_el_archivo_a_medias_si_falla_la_escritura(tmp_path):
    ruta = tmp_path / "c.json"
    guardar_alias(["ya hardy"], str(ruta))

    with pytest.raises(OSError):
        guardar_alias(["otro alias"], str(tmp_path / "no_existe" / "c.json"))

    assert cargar_alias(str(ruta)) == ["ya hardy"]


def test_si_falla_el_reemplazo_el_archivo_anterior_queda_intacto_y_no_sobran_temporales(tmp_path, monkeypatch):
    ruta = tmp_path / "c.json"
    guardar_alias(["ya hardy"], str(ruta))

    def _falla(*args, **kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr(calibracion.os, "replace", _falla)
    with pytest.raises(OSError):
        guardar_alias(["otro alias"], str(ruta))

    assert cargar_alias(str(ruta)) == ["ya hardy"]
    assert os.listdir(tmp_path) == ["c.json"]


def test_la_ruta_por_defecto_es_el_archivo_del_proyecto_y_esta_ignorada_por_git():
    from app import config

    assert calibracion.RUTA_CONFIG_JARVIS == config.RUTA_CONFIG_JARVIS
    assert os.path.basename(config.RUTA_CONFIG_JARVIS) == "jarvis_config.json"
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(raiz, ".gitignore"), encoding="utf-8") as f:
        assert "jarvis_config.json" in f.read().split()


# ---------------- plan 1C: sesion de calibracion ----------------

def test_la_sesion_con_los_datos_medidos():
    from app.jarvis.calibracion import SesionDeCalibracion

    sesion = SesionDeCalibracion()
    completas = []
    restantes = []
    for hipotesis in MEDIDO:
        restantes.append(sesion.restantes)
        completas.append(sesion.agregar(hipotesis))

    assert completas == [False, False, False, False, True]
    assert restantes == [5, 4, 3, 2, 1] and sesion.restantes == 0
    resultado = sesion.resultado()
    assert (resultado.alias, resultado.reconocidas, resultado.total) == (["ya hardy"], 2, 5)


def test_una_sexta_llamada_no_cambia_el_resultado():
    from app.jarvis.calibracion import SesionDeCalibracion

    sesion = SesionDeCalibracion()
    for hipotesis in MEDIDO:
        sesion.agregar(hipotesis)
    antes = sesion.resultado()

    assert sesion.agregar(["otra cosa", "otra cosa"]) is True
    assert sesion.agregar(["otra cosa", "otra cosa"]) is True

    assert sesion.resultado() == antes


def test_una_repeticion_vacia_cuenta_pero_no_se_reconoce():
    from app.jarvis.calibracion import SesionDeCalibracion

    sesion = SesionDeCalibracion(repeticiones=2)
    sesion.agregar([])
    assert sesion.agregar(["jarvis"]) is True

    resultado = sesion.resultado()
    assert (resultado.alias, resultado.reconocidas, resultado.total) == ([], 1, 2)


def test_solo_las_variantes_de_la_base_cuentan_como_reconocidas():
    from app.jarvis.calibracion import SesionDeCalibracion

    sesion = SesionDeCalibracion(repeticiones=2)
    sesion.agregar(["Charles"])      # variante de la lista base
    sesion.agregar(["ya hardy"])     # no esta en la base: solo seria un alias nuevo

    assert sesion.resultado().reconocidas == 1


def test_el_resumen_con_alias_nombra_los_alias_y_los_intentos():
    from app.jarvis.calibracion import ResultadoCalibracion

    texto = ResultadoCalibracion(["ya hardy", "yar bis"], 2, 5).resumen()

    assert "ya hardy" in texto and "yar bis" in texto and "2 de 5" in texto


def test_el_resumen_sin_alias_depende_de_cuantas_se_reconocieron():
    from app.jarvis.calibracion import ResultadoCalibracion

    assert "No hacen falta" in ResultadoCalibracion([], 4, 5).resumen()
    assert "otro micrófono" in ResultadoCalibracion([], 1, 5).resumen()


# ---------------- menores 1B: robustez de la lectura y la escritura de alias ----------------

def test_un_json_muy_anidado_no_lanza_RecursionError(tmp_path):
    ruta = tmp_path / "c.json"
    ruta.write_text('{"alias": ' + "[" * 5000 + "]" * 5000 + "}", encoding="utf-8")

    assert cargar_alias(str(ruta)) == []


def test_guardar_alias_fuerza_el_disco_antes_de_reemplazar(tmp_path, monkeypatch):
    orden = []
    monkeypatch.setattr(calibracion.os, "fsync", lambda fd: orden.append("fsync"))
    real = calibracion.os.replace
    monkeypatch.setattr(calibracion.os, "replace", lambda a, b: orden.append("replace") or real(a, b))

    guardar_alias(["ya hardy"], str(tmp_path / "c.json"))

    assert orden == ["fsync", "replace"]


def test_los_temporales_de_la_calibracion_estan_en_gitignore():
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(raiz, ".gitignore"), encoding="utf-8") as f:
        lineas = f.read().split()

    assert ".jarvis_config_*.tmp" in lineas


def test_las_palabras_de_confirmacion_son_publicas_y_calibracion_no_importa_privados():
    import inspect

    from app.jarvis import confirmacion

    assert confirmacion.PALABRAS_DE_CONFIRMACION == (confirmacion._ACEPTAR | confirmacion._CANCELAR
                                                     | confirmacion._CORTESIA)
    assert "_ACEPTAR" not in inspect.getsource(calibracion) and "_CANCELAR" not in inspect.getsource(calibracion)
    assert confirmacion.PALABRAS_DE_CONFIRMACION <= calibracion.RESERVADAS
