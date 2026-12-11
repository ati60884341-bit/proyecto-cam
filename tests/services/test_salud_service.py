"""Radar Fase 2A: hilos de cuidado local (busqueda de IP). Se llama a run() directo: sin hilos ni red de verdad."""
from app.services.salud_service import BusquedaIpThread


def test_el_hilo_emite_la_ip_si_aparece():
    hilo = BusquedaIpThread("Patio", "AA:BB:CC:DD:EE:01", "192.168.1.0/24", buscar=lambda mac, rango, cancelar: "192.168.1.77")
    recibidas = []
    hilo.encontrada.connect(lambda zona, ip: recibidas.append((zona, ip)))

    hilo.run()

    assert recibidas == [("Patio", "192.168.1.77")]


def test_el_hilo_no_emite_nada_si_no_aparece_o_la_busqueda_falla():
    def falla(mac, rango, cancelar):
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
                            buscar=lambda mac, rango, cancelar: visto.append(cancelar()))

    hilo.run()
    hilo.cancelar()
    hilo.run()

    assert visto == [False, True]
