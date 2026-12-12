"""Radar Fase 2A: hilos de cuidado local (busqueda de IP). Se llama a run() directo: sin hilos ni red de verdad."""
from app.services.salud_service import BusquedaIpThread


def test_el_hilo_emite_la_ip_si_aparece():
    hilo = BusquedaIpThread("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24", buscar=lambda mac, rango, cancelar, ip_actual=None: "192.168.1.77")
    recibidas = []
    hilo.encontrada.connect(lambda zona, ip: recibidas.append((zona, ip)))

    hilo.run()

    assert recibidas == [("Patio", "192.168.1.77")]


def test_el_hilo_no_emite_nada_si_no_aparece_o_la_busqueda_falla():
    def falla(mac, rango, cancelar, ip_actual=None):
        raise OSError("sin red")

    recibidas = []
    for buscar in (lambda mac, rango, cancelar: None, falla):
        hilo = BusquedaIpThread("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24", buscar=buscar)
        hilo.encontrada.connect(lambda zona, ip: recibidas.append(ip))
        hilo.run()

    assert recibidas == []


def test_cancelar_se_le_pasa_a_la_busqueda():
    visto = []
    hilo = BusquedaIpThread("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24",
                            buscar=lambda mac, rango, cancelar, ip_actual=None: visto.append(cancelar()))

    hilo.run()
    hilo.cancelar()
    hilo.run()

    assert visto == [False, True]


# ---------------- revisar hora y seguridad / corregir hora ----------------
from app.deteccion import salud
from app.deteccion.auditoria import Hallazgo
from app.services.salud_service import CorregirHoraThread, RevisionThread

HALLAZGO = Hallazgo("telnet_abierto", "alta", "Telnet abierto", "explicacion", "recomendacion")
HORA = {"hora_camara_utc": "2026-12-11T12:00:12", "referencia_utc": "2026-12-11T12:00:00", "fuente": "internet",
        "diferencia_seg": 12.0, "desviada": True, "reloj_equipo_desviado": False}


def correr(hilo):
    salida = []
    hilo.resultado.connect(salida.append)
    hilo.run()
    return salida[0]


def sin_hora(*a):
    raise AssertionError("no debia leer la hora sin credenciales")


def test_revision_sin_credenciales_solo_audita():
    hilo = RevisionThread("10.0.0.5", 80, "", "", revisar_hora=sin_hora, auditar=lambda ip, puerto: [HALLAZGO])

    r = correr(hilo)

    assert r["hora"] is None and r["mensaje_hora"] == "Falta usuario y clave para leer la hora."
    assert r["ip"] == "10.0.0.5" and r["hallazgos"] == [HALLAZGO.a_dict()]


def test_revision_con_credenciales_trae_hora_y_hallazgos():
    visto = []
    hilo = RevisionThread("10.0.0.5", 2020, "admin", "s3creta",
                          revisar_hora=lambda ip, puerto, u, c: visto.append((ip, puerto, u, c)) or HORA,
                          auditar=lambda ip, puerto: visto.append((ip, puerto)) or [])

    r = correr(hilo)

    assert r["hora"] == HORA and r["mensaje_hora"] is None and r["hallazgos"] == []
    assert ("10.0.0.5", 2020, "admin", "s3creta") in visto and ("10.0.0.5", 2020) in visto


def test_una_hora_que_falla_o_una_auditoria_que_falla_no_rompen_la_revision():
    def error_hora(*a):
        raise salud.ErrorHora("Usuario o clave incorrectos.")

    def error_auditoria(*a):
        raise OSError("sin red")

    r = correr(RevisionThread("10.0.0.5", 80, "admin", "x", revisar_hora=error_hora, auditar=error_auditoria))

    assert r["hora"] is None and r["mensaje_hora"] == "Usuario o clave incorrectos." and r["hallazgos"] is None


def test_el_hilo_borra_la_clave_al_terminar():
    revision = RevisionThread("10.0.0.5", 80, "admin", "s3creta", revisar_hora=lambda *a: HORA, auditar=lambda *a: [])
    correccion = CorregirHoraThread("10.0.0.5", 80, "admin", "s3creta", corregir=lambda *a: HORA)

    correr(revision)
    correccion.run()

    assert revision.clave == "" and correccion.clave == ""


def test_corregir_emite_el_resultado_con_la_ip_o_el_motivo_del_fallo():
    def sin_internet(*a):
        raise salud.ErrorHora("Sin internet no hay una hora de referencia verificada.")

    ok, mal = [], []
    bueno = CorregirHoraThread("10.0.0.5", 80, "admin", "x", corregir=lambda *a: dict(HORA, desviada=False))
    bueno.corregida.connect(ok.append)
    bueno.run()
    malo = CorregirHoraThread("10.0.0.5", 80, "admin", "x", corregir=sin_internet)
    malo.fallo.connect(mal.append)
    malo.run()

    assert ok[0]["ip"] == "10.0.0.5" and ok[0]["desviada"] is False
    assert mal == ["Sin internet no hay una hora de referencia verificada."]


# ---------------- actualizar el catalogo (Fase 2B) ----------------
from app.deteccion.actualizacion import ResultadoActualizacion
from app.services.salud_service import ActualizarCatalogoThread


def test_el_hilo_del_catalogo_emite_el_resultado():
    hilo = ActualizarCatalogoThread(actualizar=lambda: ResultadoActualizacion("actualizado", 5, "Catálogo actualizado a la versión 5."))
    salida = []
    hilo.resultado.connect(salida.append)

    hilo.run()

    assert salida == [{"estado": "actualizado", "version": 5, "mensaje": "Catálogo actualizado a la versión 5."}]


def test_una_excepcion_al_actualizar_se_vuelve_sin_internet():
    def falla():
        raise OSError("disco lleno")

    salida = []
    hilo = ActualizarCatalogoThread(actualizar=falla)
    hilo.resultado.connect(salida.append)

    hilo.run()

    assert salida[0]["estado"] == "sin_internet" and "No se pudo" in salida[0]["mensaje"]


def test_el_hilo_le_pasa_a_la_busqueda_la_ip_actual_de_la_camara():
    visto = []
    hilo = BusquedaIpThread("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24", ip_actual="192.168.1.10",
                            buscar=lambda mac, rango, cancelar, ip_actual=None: visto.append(ip_actual))

    hilo.run()

    assert visto == ["192.168.1.10"]
