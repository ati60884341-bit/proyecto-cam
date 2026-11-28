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
