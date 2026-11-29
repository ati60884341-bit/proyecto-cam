"""Tanda 2, Tarea 5: reporte de incidencias en PDF (datos con modelos inyectados, sin BD; PDF en una carpeta temporal)."""
import re
from datetime import datetime, timedelta

import pytest

from app.services import reporte_service

AHORA = datetime(2026, 11, 28, 15, 30, 45)


def _fila(i, tipo="Sabotaje", zona="Patio", atendida=False):
    return {"IdIncidencia": i, "Zona": zona, "Tipo": tipo, "Severidad": "Alta", "Descripcion": "x",
            "FechaHora": datetime(2026, 11, 28, 9, 0) + timedelta(minutes=i), "Atendida": atendida}


class Modelos:
    def __init__(self, por_tipo=None, por_zona=None, filas=None):
        self.por_tipo = [{"Tipo": "Sabotaje", "Total": 5}, {"Tipo": "Fatiga", "Total": 2}] if por_tipo is None else por_tipo
        self.por_zona = [{"Zona": "Patio", "Total": 7}] if por_zona is None else por_zona
        self.filas = [_fila(1), _fila(2, "Fatiga", "Ingreso", True)] if filas is None else filas
        self.llamadas = []

    def conteo_por_tipo(self, **kw):
        self.llamadas.append(("tipo", kw))
        return self.por_tipo

    def conteo_por_zona(self, **kw):
        self.llamadas.append(("zona", kw))
        return self.por_zona

    def listar(self, **kw):
        self.llamadas.append(("listar", kw))
        return self.filas


def datos(minutos=None, **kw):
    m = Modelos(**kw)
    return reporte_service.datos_del_reporte(minutos, AHORA, conteo_por_tipo=m.conteo_por_tipo,
                                             conteo_por_zona=m.conteo_por_zona, listar=m.listar), m


# ---------------- datos ----------------

def test_por_defecto_el_reporte_es_de_hoy_desde_la_medianoche():
    d, m = datos(None)

    assert d["desde"] == datetime(2026, 11, 28, 0, 0, 0) and d["hasta"] == AHORA and d["etiqueta"] == "hoy"
    assert ("tipo", {"desde": d["desde"], "hasta": AHORA}) in m.llamadas
    assert ("zona", {"desde": d["desde"], "hasta": AHORA}) in m.llamadas


def test_el_total_suma_los_conteos_por_tipo_y_se_copian_las_series():
    d, _ = datos(None)

    assert d["total"] == 7 and d["por_tipo"] == [{"Tipo": "Sabotaje", "Total": 5}, {"Tipo": "Fatiga", "Total": 2}]
    assert d["por_zona"] == [{"Zona": "Patio", "Total": 7}] and len(d["incidencias"]) == 2 and d["truncado"] is False


@pytest.mark.parametrize("minutos, etiqueta", [
    (60, "última hora"), (180, "últimas 3 horas"), (45, "últimos 45 minutos"), (1, "último minuto"),
])
def test_una_ventana_en_minutos_cuenta_hacia_atras_desde_ahora(minutos, etiqueta):
    d, _ = datos(minutos)

    assert d["desde"] == AHORA - timedelta(minutes=minutos) and d["etiqueta"] == etiqueta


def test_con_mas_de_200_incidencias_se_recorta_y_se_avisa():
    d, m = datos(None, filas=[_fila(i) for i in range(201)])

    assert len(d["incidencias"]) == 200 and d["truncado"] is True
    assert ("listar", {"limite": 201, "desde": d["desde"], "hasta": AHORA}) in m.llamadas


def test_exactamente_200_no_es_truncado():
    d, _ = datos(None, filas=[_fila(i) for i in range(200)])

    assert len(d["incidencias"]) == 200 and d["truncado"] is False


# ---------------- PDF ----------------

def _paginas(ruta):
    with open(ruta, "rb") as f:
        return len(re.findall(rb"/Type\s*/Page\b", f.read()))


def test_generar_pdf_crea_un_archivo_pdf_con_nombre_de_fecha_y_hora(tmp_path):
    d, _ = datos(None)

    ruta = reporte_service.generar_pdf(d, str(tmp_path / "reportes"), AHORA)     # la carpeta no existe: se crea

    assert ruta.endswith("reporte_20261128_153045.pdf")
    with open(ruta, "rb") as f:
        assert f.read(5) == b"%PDF-"
    assert _paginas(ruta) >= 1


def test_dos_reportes_en_el_mismo_segundo_nunca_se_sobrescriben(tmp_path):
    d, _ = datos(None)

    primera = reporte_service.generar_pdf(d, str(tmp_path), AHORA)
    segunda = reporte_service.generar_pdf(d, str(tmp_path), AHORA)
    tercera = reporte_service.generar_pdf(d, str(tmp_path), AHORA)

    assert primera.endswith("reporte_20261128_153045.pdf")
    assert segunda.endswith("reporte_20261128_153045_2.pdf") and tercera.endswith("reporte_20261128_153045_3.pdf")
    assert len({primera, segunda, tercera}) == 3


def test_sin_incidencias_tambien_genera_un_pdf_valido(tmp_path):
    d, _ = datos(None, por_tipo=[], por_zona=[], filas=[])

    ruta = reporte_service.generar_pdf(d, str(tmp_path), AHORA)

    with open(ruta, "rb") as f:
        assert f.read(5) == b"%PDF-"
    assert d["total"] == 0 and _paginas(ruta) == 1          # solo la portada: no hay tabla que paginar


def test_la_tabla_se_pagina(tmp_path):
    d, _ = datos(None, filas=[_fila(i) for i in range(120)])

    assert _paginas(reporte_service.generar_pdf(d, str(tmp_path), AHORA)) >= 3


def test_un_reporte_recortado_igual_se_genera(tmp_path):
    d, _ = datos(None, filas=[_fila(i) for i in range(201)])

    ruta = reporte_service.generar_pdf(d, str(tmp_path), AHORA)

    assert _paginas(ruta) >= 3


def test_si_falla_al_dibujar_no_queda_un_archivo_a_medias_y_el_error_se_propaga(tmp_path, monkeypatch):
    d, _ = datos(None)

    def falla(*a, **k):
        raise RuntimeError("matplotlib roto")

    monkeypatch.setattr(reporte_service, "_portada", falla)

    with pytest.raises(RuntimeError):
        reporte_service.generar_pdf(d, str(tmp_path), AHORA)

    assert list(tmp_path.iterdir()) == []


def test_los_textos_con_tildes_y_enes_no_rompen_el_pdf(tmp_path):
    d, _ = datos(None, por_zona=[{"Zona": "Almacén Ñandú", "Total": 3}], filas=[_fila(1, zona="Almacén Ñandú")])

    ruta = reporte_service.generar_pdf(d, str(tmp_path), AHORA)

    assert _paginas(ruta) >= 2
