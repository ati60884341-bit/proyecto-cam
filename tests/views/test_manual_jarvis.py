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


# ---------------- Fase 3: contexto, aclaraciones, sugerencias, silencio ----------------

PUNTOS_FASE_3 = ["acércalo más", "otra vez", "regrésalo", "¿y en el ingreso?", "5 minutos", "atiende esa",
                 "qué me recomiendas", "habla otra vez", "ayuda", "Te escucho", "10 segundos", "¿y ayer?", "pide confirmación"]

# frase, frases previas que arman el contexto, destino esperado (como lo mide scripts/evaluar_asistente.enrutar)
FRASES_FASE_3 = [
    ("acércalo más", ["acerca el patio"], "comando"), ("regrésalo", ["acerca el patio"], "comando"),
    ("otra vez", ["aleja el pasillo"], "comando"), ("¿y en el ingreso?", ["acerca el patio"], "comando"),
    ("un poco más a la derecha", ["mueve la cámara del pasillo a la izquierda"], "comando"),
    ("¿qué me recomiendas?", [], "pendiente"), ("silencio", [], "comando"), ("habla otra vez", [], "comando"),
    ("ayuda", [], "responde"), ("tómale una foto", ["acerca el patio"], "pendiente"),
]


def test_el_manual_explica_la_fase_3_y_ya_no_dice_que_atiende_esa_no_se_entiende():
    for punto in PUNTOS_FASE_3:
        assert punto in MANUAL_COMANDOS_HTML, punto
    assert "todavía no se entiende (falta saber a cuál te refieres)" not in MANUAL_COMANDOS_HTML


def test_el_readme_explica_la_fase_3():
    seccion = _seccion_5c()
    for punto in PUNTOS_FASE_3:
        assert punto in seccion, punto
    assert "llega con el contexto de la Fase 3" not in seccion


def test_cada_frase_de_la_fase_3_hace_lo_que_el_manual_dice():
    from datetime import datetime

    from scripts import evaluar_asistente as ev

    zonas = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]
    for frase, previas, destino in FRASES_FASE_3:
        assert ev.enrutar(frase, zonas, datetime(2026, 11, 28, 12, 0), previas)["destino"] == destino, frase
        assert frase in MANUAL_COMANDOS_HTML or frase.replace("á", "a") in MANUAL_COMANDOS_HTML or frase == "tómale una foto"


def test_el_manual_dice_que_una_foto_con_la_zona_del_contexto_pide_confirmacion_y_que_el_pánico_solo_se_ve():
    assert "tómale una foto" in MANUAL_COMANDOS_HTML and "pide confirmación" in MANUAL_COMANDOS_HTML
    assert "solo se ve en pantalla" in MANUAL_COMANDOS_HTML


def test_existen_las_instrucciones_del_conjunto_ciego_y_la_lista_de_prueba_manual_de_la_fase_3():
    base = os.path.join(os.path.dirname(README), "docs", "resultados")
    with open(os.path.join(base, "instrucciones_conjunto_ciego.md"), encoding="utf-8") as f:
        ciego = f.read()
    for punto in ("10 situaciones", "3 formas", "sin mirar el manual", "30 frases", "solo vale si las redactas tú",
                  "recolectar", "etiquetar", "medir", "pendiente"):
        assert punto in ciego, punto
    with open(os.path.join(base, "prueba_manual_jarvis_fase3.md"), encoding="utf-8") as f:
        manual = f.read()
    for punto in ("5 minutos", "aclaración", "atiende esa", "sensible", "silencio", "ayuda", "evaluar_jarvis_audio.py",
                  "Qué anotar", "prueba_manual_jarvis_fase2.md"):
        assert punto in manual, punto


FRASES_TANDA_2 = ["manda una prueba a telegram", "manda la última evidencia del patio al celular",
                  "genera el reporte de hoy", "inicia la ronda", "detén la ronda", "Alias de zona", "siempre confirmación"]


def test_el_manual_documenta_telegram_reporte_ronda_y_alias():
    for frase in FRASES_TANDA_2:
        assert frase in MANUAL_COMANDOS_HTML, frase
    assert "a mano" in MANUAL_COMANDOS_HTML and "reportes" in MANUAL_COMANDOS_HTML


def test_la_ayuda_en_pantalla_nombra_lo_nuevo_y_la_de_voz_no_nombra_nada_sensible():
    from app.jarvis.acciones import MENSAJE_AYUDA, MENSAJE_AYUDA_VOZ

    for palabra in ("Telegram", "reporte", "ronda", "alias", "a mano en Cámaras"):
        assert palabra in MENSAJE_AYUDA, palabra
    for prohibida in ("anico", "menaza", "sabotaje", "Telegram"):
        assert prohibida not in MENSAJE_AYUDA_VOZ, prohibida
    assert "El detalle está en pantalla" in MENSAJE_AYUDA_VOZ


def test_el_readme_describe_la_tanda_2_y_sus_limites():
    with open(README, encoding="utf-8") as f:
        texto = f.read()
    seccion = texto[texto.index("## 5c. Jarvis"):]
    seccion = seccion[:seccion.index("\n## 6.")]
    for punto in ("Tanda 2", "07_alias_zonas.sql", "reportes/", "ronda", "prueba_manual_jarvis_tanda2.md",
                  "no probado contra la red real"):
        assert punto in seccion, punto


def test_el_manual_dice_que_los_comandos_se_adaptan_a_cada_camara_y_que_el_radar_es_a_mano():
    assert "se adaptan a cada cámara" in MANUAL_COMANDOS_HTML and "Radar" in MANUAL_COMANDOS_HTML
    assert "buscar o agregar cámaras" in MANUAL_COMANDOS_HTML
