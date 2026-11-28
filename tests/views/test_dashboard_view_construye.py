from PyQt6.QtWidgets import QComboBox

from app.views.dashboard_view import DashboardView


def test_dashboard_view_se_construye_sin_camaras():
    """Con el PyQt6 instalado (6.12.1) la vista no se construia: usaba un nombre de
    enum que ese PyQt6 no tiene (AdjustToMinimumContentsLength)."""
    vista = DashboardView([])

    assert vista.combo_microfono.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon


def test_dashboard_view_se_construye_con_una_camara():
    camara = {"Zona": "Patio", "Nombre": "Camara Patio"}

    vista = DashboardView([camara])

    assert "Patio" in vista.zona_frames
