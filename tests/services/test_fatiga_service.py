from app.services.fatiga_service import AuditorFatiga


def test_solicitud_activa_sigue_el_ciclo_de_la_solicitud():
    auditor = AuditorFatiga()
    try:
        assert auditor.solicitud_activa is False

        auditor._solicitar()
        assert auditor.solicitud_activa is True

        auditor.confirmar()
        assert auditor.solicitud_activa is False

        auditor._solicitar()
        auditor._marcar_fatiga()
        auditor._timer_tolerancia.stop()
        assert auditor.solicitud_activa is False
    finally:
        auditor.detener()


def test_confirmar_sin_solicitud_no_emite():
    auditor = AuditorFatiga()
    emitidas = []
    auditor.confirmado.connect(lambda: emitidas.append(1))

    auditor.confirmar()

    assert emitidas == []
