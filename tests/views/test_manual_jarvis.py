import os

from app.views.dashboard_view import MANUAL_COMANDOS_HTML

README = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "README.md")

PUNTOS = ["jarvis", "Charles", "15 segundos", "Calibrar", "Escuché", "Silenciar", "apaga la detección de amenazas",
          "a mano"]


def test_el_manual_describe_como_hablarle_a_jarvis():
    for punto in PUNTOS:
        assert punto in MANUAL_COMANDOS_HTML, punto
    assert "jarvis, sí" in MANUAL_COMANDOS_HTML
    assert "No hace falta ninguna palabra de activacion" not in MANUAL_COMANDOS_HTML


def test_el_manual_dice_que_el_panico_la_eliminacion_y_el_gesto_son_a_mano():
    for tema in ("pánico", "eliminar evidencias", "quitar cámaras", "Telegram", "gesto"):
        assert tema in MANUAL_COMANDOS_HTML, tema


def test_el_readme_tiene_la_seccion_de_jarvis_con_los_mismos_puntos():
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    seccion = texto[texto.index("## 5c. Jarvis"):]
    seccion = seccion[:seccion.index("\n## 6.")]
    for punto in PUNTOS + ["jarvis_config.json", "ComandosVoz", "no es un control de acceso"]:
        assert punto in seccion, punto


FRASES_DEL_README = [
    "amplía el patio", "muéstrame el ingreso", "toma una foto del patio", "captura el ingreso", "acerca el patio",
    "haz zoom en el ingreso", "aleja el estacionamiento", "regresa el zoom a normal en el patio",
    "mueve la cámara del pasillo a la derecha", "vista general", "apaga la detección de amenazas",
    "activa la detección de amenazas",
]


def _seccion_5_del_readme():
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    seccion = texto[texto.index("## 5. Manual de comandos de voz"):]
    return seccion[:seccion.index("\n## 5b.")]


def test_el_readme_no_promete_las_frases_zona_mas_accion_de_antes_Review_final_I3():
    seccion = _seccion_5_del_readme()

    assert "siguen funcionando" not in seccion
    filas_de_la_tabla = [linea for linea in seccion.splitlines() if linea.startswith("|")]
    for frase in ("patio ampliar", "ingreso capturar", "estacionamiento acercar", "patio mover derecha"):
        assert not any(frase in fila for fila in filas_de_la_tabla), frase     # ya no se ofrecen como ejemplo
    assert "ya no se interpretan" in seccion


def test_cada_frase_de_ejemplo_del_readme_es_un_comando_de_verdad():
    from app.jarvis.interprete import interpretar

    seccion = _seccion_5_del_readme()
    zonas = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
    for frase in FRASES_DEL_README:
        assert frase in seccion, frase
        assert interpretar(frase, zonas).tipo == "comando", frase
