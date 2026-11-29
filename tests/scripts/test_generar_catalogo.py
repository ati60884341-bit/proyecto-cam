"""Radar, Tarea 2: el generador del catalogo (la tabla OUI sale del CSV publico del IEEE, no de memoria)."""
import json

from app.deteccion.catalogo import validar
from scripts import generar_catalogo as gen

# formato REAL del CSV del IEEE; las filas son entradas verdaderas del registro publico (leidas al construir el catalogo)
CSV = (
    "Registry,Assignment,Organization Name,Organization Address\n"
    'MA-L,0C75D2,"Hangzhou Hikvision Digital Technology Co.,Ltd.","No.555 Qianmo Road Hangzhou CN 310052"\n'
    'MA-L,74C929,"Zhejiang Dahua Technology Co., Ltd.","No.1199 Bin An Road Hangzhou CN 310053"\n'
    'MA-L,64F2FB,"Hangzhou Ezviz Software Co.,Ltd.","Hangzhou CN"\n'
    'MA-L,34F716,"TP-LINK TECHNOLOGIES CO.,LTD.","Shenzhen CN"\n'
    'MA-L,286FB9,"Nokia Shanghai Bell Co., Ltd.","Shanghai CN"\n'
    'MA-L,58C876,"China Mobile (Hangzhou) Information Technology Co., Ltd.","Hangzhou CN"\n'
    'MA-M,70B3D5A,"Un Fabricante Cualquiera","Algun lugar"\n'
)


def test_solo_entran_los_fabricantes_de_video_y_de_los_tp_link_con_su_marca(tmp_path):
    archivo = tmp_path / "oui.csv"
    archivo.write_text(CSV, encoding="utf-8")

    oui = gen.oui_desde_csv(str(archivo))

    assert oui == {"0C75D2": "Hikvision", "74C929": "Dahua", "64F2FB": "EZVIZ", "34F716": "Tapo"}


def test_un_csv_sin_filas_utiles_da_un_oui_vacio(tmp_path):
    archivo = tmp_path / "vacio.csv"
    archivo.write_text("Registry,Assignment,Organization Name,Organization Address\n", encoding="utf-8")

    assert gen.oui_desde_csv(str(archivo)) == {}


def test_el_script_escribe_un_catalogo_que_la_validacion_acepta(tmp_path):
    entrada = tmp_path / "oui.csv"
    entrada.write_text(CSV, encoding="utf-8")
    salida = tmp_path / "catalogo.json"

    gen.main(["--oui", str(entrada), "--salida", str(salida), "--version", "7", "--fecha", "2026-11-29"])

    datos = json.loads(salida.read_text(encoding="utf-8"))
    catalogo = validar(datos)
    assert catalogo.version == 7 and catalogo.generado == "2026-11-29" and catalogo.avisos == []
    assert catalogo.marca_por_mac("0C75D2112233") == "Hikvision"
    assert catalogo.config_de("Tapo")["puerto_onvif"] == 2020


def test_las_marcas_a_mano_del_generador_traen_fuente_en_cada_dato():
    for marca, config in gen.MARCAS.items():
        for clave in ("puertos", "rtsp", "banners", "modelos"):
            for entrada in config.get(clave, []):
                assert entrada["fuente"].startswith("https://"), (marca, clave)
