from datetime import datetime

from app.services import asistente_reglas as r

AHORA = datetime(2026, 11, 28, 12, 0)
ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


def test_ventana_minutos():
    assert r.ventana_minutos("ultima hora", AHORA) == (60, True)
    assert r.ventana_minutos("hace 30 minutos", AHORA) == (30, True)
    assert r.ventana_minutos("hace tres dias", AHORA) == (None, False)
    assert r.ventana_minutos("sin tiempo", AHORA) == (None, True)


def test_tipos_mencionados():
    assert r.tipos_mencionados("sabotajes y panicos") == ["Sabotaje", "Panico"]
    assert r.tipos_mencionados("nada") == []


def test_quitar_zonas_y_tipos_incluye_los_sinonimos_de_varias_palabras():
    assert r.quitar_zonas("incidencias de la puerta principal", ZONAS).split() == ["incidencias", "de", "la"]
    assert r.quitar_zonas("incidencias del patio", ZONAS).split() == ["incidencias", "del"]
    assert r.quitar_tipos("incidencias de sabotajes").split() == ["incidencias", "de"]
