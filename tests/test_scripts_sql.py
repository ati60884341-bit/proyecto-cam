"""Los scripts SQL que tocan el CHECK de Incidencias.Tipo no deben dejar fuera ningun tipo, corran en el orden que corran."""
import pathlib

DB = pathlib.Path(__file__).parent.parent / "db"
TIPOS = ("Sabotaje", "Panico", "Fatiga", "Manual", "ComandoVoz", "Amenaza", "Simulacro")


def test_todos_los_scripts_del_check_de_tipo_admiten_los_siete_tipos():
    for nombre in ("01_schema.sql", "13_tipo_simulacro.sql", "14_alter_amenaza.sql"):
        texto = (DB / nombre).read_text(encoding="utf-8")
        check = next(l for l in texto.splitlines() if "Tipo IN (N'Sabotaje'" in l or "CHECK (Tipo IN" in l)
        assert all(f"N'{t}'" in check for t in TIPOS), (nombre, check)


def test_el_script_13_se_vuelve_a_correr_si_al_check_le_falta_amenaza():
    texto = (DB / "13_tipo_simulacro.sql").read_text(encoding="utf-8")

    assert "LIKE N'%Simulacro%'" in texto and "LIKE N'%Amenaza%'" in texto
