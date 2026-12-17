from PySide6.QtWidgets import QTabWidget

from app.views.dashboard_view import DashboardView

_VISTAS = []  # no se destruyen: ver test_main_window_barra


def _vista():
    vista = DashboardView([])
    _VISTAS.append(vista)
    return vista


def _pagina(vista, indice):
    return vista.pestanas_panel.widget(indice)


def test_el_panel_derecho_tiene_las_pestanas_jarvis_seguridad_y_bitacora():
    vista = _vista()

    assert isinstance(vista.pestanas_panel, QTabWidget)
    assert [vista.pestanas_panel.tabText(i) for i in range(3)] == ["Jarvis", "Seguridad", "Bitácora"]
    assert vista.pestanas_panel.currentIndex() == 0


def test_cada_control_esta_en_su_pestana():
    vista = _vista()

    for control in (vista.orbe, vista.btn_hablar, vista.combo_microfono, vista.campo_comando, vista.btn_resumen):
        assert _pagina(vista, 0).isAncestorOf(control)
    for control in (vista.btn_panico, vista.chk_gesto, vista.chk_amenaza, vista.btn_confirmar):
        assert _pagina(vista, 1).isAncestorOf(control)
    assert _pagina(vista, 2).isAncestorOf(vista.texto_log)


def test_silenciar_alarma_queda_fuera_de_las_pestanas_siempre_a_la_vista():
    vista = _vista()

    assert not vista.pestanas_panel.isAncestorOf(vista.btn_silenciar_alarma)


def test_si_hay_que_confirmar_fatiga_el_panel_salta_a_seguridad():
    vista = _vista()
    vista.pestanas_panel.setCurrentIndex(2)

    vista.set_boton_confirmar_urgente(True)

    assert vista.pestanas_panel.currentIndex() == 1


def test_quitar_la_urgencia_no_mueve_de_pestana():
    vista = _vista()
    vista.pestanas_panel.setCurrentIndex(2)

    vista.set_boton_confirmar_urgente(False)

    assert vista.pestanas_panel.currentIndex() == 2
