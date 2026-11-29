"""Tanda 2, Tarea 1: alias de zona configurables (validacion, carga en memoria y alta/baja)."""
import pytest

from app.services import alias_zona_service as servicio
from app.services.asistente_reglas import alias_de_zona, configurar_alias

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


# ---------------- normalizar ----------------

def test_normalizar_alias_quita_tildes_mayusculas_y_espacios_de_mas():
    assert servicio.normalizar_alias("  Depósito ") == "deposito"
    assert servicio.normalizar_alias("Parqueo   Norte") == "parqueo norte"


# ---------------- validar_alias: lo que acepta ----------------

@pytest.mark.parametrize("texto, zona, esperado", [
    ("Depósito", "Patio", "deposito"),
    ("  Parqueo  Norte ", "Estacionamiento", "parqueo norte"),
    ("Almacén", "Pasillo", "almacen"),
])
def test_validar_alias_acepta_un_nombre_nuevo(texto, zona, esperado):
    assert servicio.validar_alias(texto, zona, ZONAS, {}) == (True, esperado)


# ---------------- validar_alias: lo que rechaza (Review Focus 2) ----------------

@pytest.mark.parametrize("texto, zona, ocupados", [
    ("patio", "Ingreso", {}),                          # nombre de otra zona
    ("Estacionamiento", "Patio", {}),
    ("entrada", "Patio", {}),                          # sinonimo de codigo de otra zona
    ("entrada", "Ingreso", {}),                        # ... y de la propia: no aporta nada
    ("parqueo", "Pasillo", {}),
    ("puerta principal", "Patio", {}),
    ("deposito", "Ingreso", {"deposito": "Patio"}),    # ya ocupado por otra zona
    ("deposito", "Patio", {"deposito": "Patio"}),      # ya existe en la misma zona
    ("todas", "Patio", {}), ("general", "Patio", {}), ("panico", "Patio", {}), ("amenaza", "Patio", {}),
    ("jarvis", "Patio", {}), ("charles", "Patio", {}), ("derecha", "Patio", {}), ("zona", "Patio", {}),
    ("camara", "Patio", {}), ("incidencias", "Patio", {}), ("reportes", "Patio", {}), ("si", "Patio", {}),
    ("deposito norte zona", "Patio", {}),              # una palabra reservada dentro de un alias de varias
    ("acerca", "Patio", {}),                           # el normalizador la reescribe ("acercar")
    ("ab", "Patio", {}),                               # menos de 3 letras
    ("a" * 41, "Patio", {}),                           # mas de 40
    ("patio2", "Ingreso", {}), ("zona 3", "Ingreso", {}),   # digitos
    ("el patio?", "Ingreso", {}), ("deposito!", "Patio", {}),   # signos
    ("", "Patio", {}), ("    ", "Patio", {}),
    ("el patio trasero", "Ingreso", {}),               # contiene el nombre de otra zona
])
def test_validar_alias_rechaza_lo_que_podria_torcer_una_orden(texto, zona, ocupados):
    ok, motivo = servicio.validar_alias(texto, zona, ZONAS, ocupados)

    assert ok is False and isinstance(motivo, str) and motivo


def test_un_alias_de_40_letras_si_cabe():
    assert servicio.validar_alias("a" * 40, "Patio", ZONAS, {}) == (True, "a" * 40)


def test_un_alias_ya_cargado_en_el_asistente_tampoco_se_repite_en_otra_zona():
    configurar_alias({"Patio": ("deposito",)})

    ok, _ = servicio.validar_alias("deposito norte", "Ingreso", ZONAS, {})

    assert ok is False


# ---------------- cargar_en_asistente ----------------

def test_cargar_en_asistente_registra_los_alias_y_cuenta_cuantos():
    filas = [{"IdAlias": 1, "IdZona": 2, "Zona": "Patio", "Alias": "deposito"},
             {"IdAlias": 2, "IdZona": 3, "Zona": "Estacionamiento", "Alias": "Parqueo Norte"}]

    cargados = servicio.cargar_en_asistente(listar=lambda: filas)

    assert cargados == 2
    assert "deposito" in alias_de_zona("Patio")
    assert "parqueo norte" in alias_de_zona("Estacionamiento")        # se guarda normalizado
    assert "parqueadero" in alias_de_zona("Estacionamiento")          # los sinonimos de codigo siguen


def test_cargar_en_asistente_reemplaza_lo_anterior_no_acumula():
    servicio.cargar_en_asistente(listar=lambda: [{"Zona": "Patio", "Alias": "deposito"}])
    servicio.cargar_en_asistente(listar=lambda: [{"Zona": "Patio", "Alias": "bodega"}])

    assert "bodega" in alias_de_zona("Patio") and "deposito" not in alias_de_zona("Patio")


def test_cargar_en_asistente_con_la_bd_caida_o_sin_tabla_no_propaga_y_deja_solo_los_sinonimos_de_codigo():
    configurar_alias({"Patio": ("deposito",)})

    def lanza():
        raise RuntimeError("Invalid object name 'cam.ZonaAlias'")

    assert servicio.cargar_en_asistente(listar=lanza) == 0
    assert alias_de_zona("Patio") == () and "entrada" in alias_de_zona("Ingreso")


# ---------------- agregar / quitar ----------------

class _ModeloZonas:
    @staticmethod
    def listar():
        return [{"IdZona": i + 1, "Nombre": n} for i, n in enumerate(ZONAS)]


class _ModeloAlias:
    def __init__(self, filas=None):
        self.filas = list(filas or [])
        self.llamadas = []

    def listar(self):
        return list(self.filas)

    def agregar(self, id_zona, alias):
        self.llamadas.append(("agregar", id_zona, alias))
        self.filas.append({"IdAlias": 10, "IdZona": id_zona, "Zona": ZONAS[id_zona - 1], "Alias": alias})
        return 10

    def quitar(self, id_alias):
        self.llamadas.append(("quitar", id_alias))
        self.filas = [f for f in self.filas if f["IdAlias"] != id_alias]


@pytest.fixture
def modelos(monkeypatch):
    alias = _ModeloAlias()
    monkeypatch.setattr(servicio, "zona_model", _ModeloZonas)
    monkeypatch.setattr(servicio, "zona_alias_model", alias)
    return alias


def test_agregar_valida_guarda_y_recarga_el_asistente(modelos):
    ok, mensaje = servicio.agregar("Patio", "  Depósito ")

    assert ok is True and "deposito" in mensaje
    assert modelos.llamadas == [("agregar", 2, "deposito")]
    assert "deposito" in alias_de_zona("Patio")


def test_agregar_un_alias_invalido_no_toca_el_modelo(modelos):
    ok, motivo = servicio.agregar("Patio", "entrada")

    assert ok is False and motivo and modelos.llamadas == []


def test_agregar_a_una_zona_que_no_existe_se_rechaza(modelos):
    ok, motivo = servicio.agregar("Cocina", "deposito")

    assert ok is False and motivo and modelos.llamadas == []


def test_agregar_no_acepta_un_alias_ya_usado_por_otra_zona(modelos):
    servicio.agregar("Patio", "deposito")

    ok, _ = servicio.agregar("Ingreso", "deposito")

    assert ok is False and len(modelos.llamadas) == 1


def test_agregar_con_error_de_bd_lo_informa_sin_propagar(monkeypatch, modelos):
    def falla(id_zona, alias):
        raise RuntimeError("sin conexion")

    monkeypatch.setattr(modelos, "agregar", falla)

    ok, motivo = servicio.agregar("Patio", "deposito")

    assert ok is False and "No pude guardar" in motivo


def test_quitar_borra_y_recarga_el_asistente(modelos):
    servicio.agregar("Patio", "deposito")

    servicio.quitar(10)

    assert modelos.llamadas[-1] == ("quitar", 10) and "deposito" not in alias_de_zona("Patio")


# ---------------- revision final: vocabulario del interprete ----------------

@pytest.mark.parametrize("alias", [
    "tomar", "capturar", "acercar", "mandar", "enviar", "generar", "iniciar",          # verbos en infinitivo
    "una", "las", "del", "que", "luego", "pero", "tambien",                             # relleno y conectores
    "hora", "dia", "tres", "media", "hace", "cinco",                                    # tiempo y numeros
    "celular", "telefono", "prueba", "ronda", "reporte", "evidencia", "primera", "ultima",
    "sala y cocina", "deposito del celular",                                            # una palabra reservada dentro
])
def test_un_alias_no_puede_ser_una_palabra_que_el_interprete_usa_como_orden_o_relleno(alias):
    ok, motivo = servicio.validar_alias(alias, "Patio", ZONAS, {})

    assert ok is False and motivo, alias


@pytest.mark.parametrize("alias", ["deposito", "bodega", "almacen", "parqueo norte", "taller", "recepcion"])
def test_los_nombres_normales_de_un_lugar_siguen_aceptandose(alias):
    zona = "Estacionamiento" if alias == "parqueo norte" else "Patio"

    assert servicio.validar_alias(alias, zona, ZONAS, {})[0] is True, alias
