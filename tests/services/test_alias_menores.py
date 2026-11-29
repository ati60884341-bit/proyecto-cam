"""Menores de la revision final de la Tanda 2: alias contenido en el nombre de otra zona (#6), recarga y revalidacion (#9)."""
import pytest

from app.services import alias_zona_service as servicio
from app.services.asistente_reglas import alias_de_zona, configurar_alias

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


# ---------------- #6 ----------------

def test_un_alias_contenido_en_el_nombre_de_otra_zona_se_rechaza():
    ok, motivo = servicio.validar_alias("puerta", "Patio", ZONAS, {})        # 'puerta principal' es de Ingreso

    assert ok is False and "Ingreso" in motivo


def test_un_alias_contenido_en_un_alias_ocupado_por_otra_zona_se_rechaza():
    ok, _ = servicio.validar_alias("norte", "Ingreso", ZONAS, {"parqueo norte": "Estacionamiento"})

    assert ok is False


def test_lo_que_esta_contenido_en_un_nombre_de_la_propia_zona_si_se_acepta():
    assert servicio.validar_alias("puerta", "Ingreso", ZONAS, {})[0] is True
    assert servicio.validar_alias("norte", "Estacionamiento", ZONAS, {"parqueo norte": "Estacionamiento"})[0] is True


def test_una_palabra_que_solo_se_parece_no_cuenta_como_contenida():
    assert servicio.validar_alias("puertas", "Patio", ZONAS, {})[0] is True      # palabra entera, no subcadena


# ---------------- #9: revalidar al cargar ----------------

def test_cargar_ignora_las_filas_que_hoy_ya_no_serian_validas():
    filas = [{"Zona": "Patio", "Alias": "deposito"},
             {"Zona": "Patio", "Alias": "entrada"},                  # sinonimo de codigo de otra zona
             {"Zona": "Pasillo", "Alias": "tomar"},                  # palabra que el interprete usa como orden
             {"Zona": "Pasillo", "Alias": "recepcion"}]

    cargados = servicio.cargar_en_asistente(listar=lambda: filas, zonas=ZONAS)

    assert cargados == 2 and alias_de_zona("Patio") == ("deposito",) and alias_de_zona("Pasillo") == ("corredor", "recepcion")


def test_un_alias_que_hoy_coincide_con_una_zona_creada_despues_se_ignora():
    servicio.cargar_en_asistente(listar=lambda: [{"Zona": "Patio", "Alias": "taller"}],
                                 zonas=[*ZONAS, "Taller"])

    assert alias_de_zona("Patio") == ()


def test_con_la_bd_caida_al_recargar_se_conservan_los_alias_que_ya_estaban_en_memoria():
    configurar_alias({"Patio": ("deposito",)})

    def lanza():
        raise RuntimeError("sin conexion")

    assert servicio.cargar_en_asistente(listar=lanza, zonas=ZONAS) == 0
    assert alias_de_zona("Patio") == ("deposito",)


def test_en_modo_estricto_un_error_se_propaga_y_no_toca_la_memoria():
    configurar_alias({"Patio": ("deposito",)})

    def lanza():
        raise RuntimeError("sin conexion")

    with pytest.raises(RuntimeError):
        servicio.cargar_en_asistente(listar=lanza, zonas=ZONAS, estricto=True)
    assert alias_de_zona("Patio") == ("deposito",)


class _Zonas:
    @staticmethod
    def listar():
        return [{"IdZona": i + 1, "Nombre": n} for i, n in enumerate(ZONAS)]


class _Alias:
    def __init__(self):
        self.guardados, self.falla_recarga, self.lecturas = [], False, 0

    def listar(self):
        self.lecturas += 1
        if self.falla_recarga and self.lecturas > 1:         # la primera lectura es la de 'ocupados'
            raise RuntimeError("sin conexion")
        return [{"IdAlias": 1, "IdZona": 2, "Zona": "Patio", "Alias": a} for a in self.guardados]

    def agregar(self, id_zona, alias):
        self.guardados.append(alias)
        return 1

    def quitar(self, id_alias):
        self.guardados.clear()


def test_si_la_recarga_falla_tras_guardar_se_avisa_que_hay_que_reiniciar_sin_borrar_los_alias(monkeypatch):
    modelo = _Alias()
    modelo.falla_recarga = True
    monkeypatch.setattr(servicio, "zona_model", _Zonas)
    monkeypatch.setattr(servicio, "zona_alias_model", modelo)
    configurar_alias({"Patio": ("bodega",)})

    ok, mensaje = servicio.agregar("Patio", "deposito")

    assert ok is True and "reinicia" in mensaje.lower() and modelo.guardados == ["deposito"]
    assert alias_de_zona("Patio") == ("bodega",)             # lo que ya funcionaba no se pierde


def test_quitar_con_la_recarga_caida_propaga_para_que_la_pantalla_lo_avise(monkeypatch):
    modelo = _Alias()
    modelo.falla_recarga = True
    modelo.lecturas = 1
    monkeypatch.setattr(servicio, "zona_model", _Zonas)
    monkeypatch.setattr(servicio, "zona_alias_model", modelo)

    with pytest.raises(RuntimeError):
        servicio.quitar(1)
