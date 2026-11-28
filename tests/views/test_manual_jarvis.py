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


# ---------------- Fase 2 ----------------

PUNTOS_FASE_2 = ["abre incidencias", "sin atender", "atiende", "sigo atento", "cierra el turno", "verifica la evidencia",
                 "cámaras caídas", "reconecta", "a mano"]

FRASES_FASE_2 = {
    "abre las incidencias del patio sin atender": "abrir_pantalla",
    "muéstrame la última evidencia del patio": "abrir_pantalla",
    "atiende todas las incidencias de sabotaje": "atender_incidencias",
    "atiende la última del patio": "atender_incidencias",
    "abre el turno": "turno_abrir",
    "cierra el turno": "turno_cerrar",
    "sigo atento": "fatiga_ok",
    "verifica la evidencia 5": "verificar_evidencia",
    "qué cámaras están caídas": "estado_camaras",
    "cuánto llevo de turno": "estado_turno",
    "reconecta la cámara del patio": "reconectar",
}


def _seccion_5c():
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    seccion = texto[texto.index("## 5c. Jarvis"):]
    return seccion[:seccion.index("\n## 6.")]


def test_el_manual_explica_la_fase_2():
    for punto in PUNTOS_FASE_2:
        assert punto in MANUAL_COMANDOS_HTML, punto
    assert "Pánico y Amenaza" in MANUAL_COMANDOS_HTML and "50" in MANUAL_COMANDOS_HTML


def test_el_readme_explica_la_fase_2_y_el_limite_de_pánico_y_amenaza():
    seccion = _seccion_5c()
    for punto in PUNTOS_FASE_2:
        assert punto in seccion, punto
    assert "Pánico y Amenaza" in seccion and "hasta 50" in seccion
    assert "muéstrame las incidencias" in seccion and "abre incidencias" in seccion


def test_cada_frase_de_ejemplo_de_la_fase_2_es_un_comando_de_verdad():
    from app.jarvis.interprete import interpretar

    seccion = _seccion_5c()
    zonas = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
    for frase, accion in FRASES_FASE_2.items():
        assert frase in seccion, frase
        assert interpretar(frase, zonas).accion == accion, frase


def test_existe_la_lista_de_prueba_manual_de_la_fase_2():
    ruta = os.path.join(os.path.dirname(README), "docs", "resultados", "prueba_manual_jarvis_fase2.md")
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    for punto in ("pánico", "Atender", "sigo atento", "Verificar", "Qué anotar"):
        assert punto in texto, punto


# ---------------- menores 1C: el manual dice lo que el codigo hace ----------------

def test_el_manual_no_trae_erratas_ni_promete_de_mas_en_la_calibracion():
    assert "olívidalo" not in MANUAL_COMANDOS_HTML and "olvídalo" in MANUAL_COMANDOS_HTML
    assert "Durante la calibración ninguna frase se ejecuta" not in MANUAL_COMANDOS_HTML
    assert "ninguna frase hablada" in MANUAL_COMANDOS_HTML and "escritas" in MANUAL_COMANDOS_HTML


def test_el_manual_explica_donde_vale_la_palabra_de_activacion_y_las_ordenes_de_una_en_una():
    assert "en medio de la frase" not in MANUAL_COMANDOS_HTML
    assert "al principio" in MANUAL_COMANDOS_HTML and "al final" in MANUAL_COMANDOS_HTML
    assert "Dime una orden a la vez" in MANUAL_COMANDOS_HTML
    assert "¿sí?" in MANUAL_COMANDOS_HTML


def test_la_lista_de_prueba_de_1c_no_promete_de_mas_en_la_calibracion():
    ruta = os.path.join(os.path.dirname(README), "docs", "resultados", "prueba_manual_jarvis_1c.md")
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()

    assert "nada se ejecuta aunque digas una orden" not in texto
    assert "ninguna orden hablada se ejecuta" in texto


def test_el_manual_explica_que_pasa_si_jarvis_va_en_medio():
    assert "detrás solo" in MANUAL_COMANDOS_HTML and "Di «jarvis» al principio o al final" in MANUAL_COMANDOS_HTML


def test_la_lista_de_prueba_de_1c_cubre_lo_nuevo_del_barrido():
    ruta = os.path.join(os.path.dirname(README), "docs", "resultados", "prueba_manual_jarvis_1c.md")
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()

    for punto in ("al principio o al final", "Dime una orden a la vez", "descarté el audio", "(usé:"):
        assert punto in texto, punto
