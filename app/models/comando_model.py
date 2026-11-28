import time

import pyodbc

from app.database.conexion_bd import execute, query

_SQL_ANTERIOR = "INSERT INTO cam.ComandosVoz (IdUsuario, Comando, Resultado) VALUES (?, ?, ?)"
_SQL_CON_AUDITORIA = (
    "INSERT INTO cam.ComandosVoz (IdUsuario, Comando, Resultado, Origen, ConfirmadaPor) VALUES (?, ?, ?, ?, ?)"
)
_LARGO_MAXIMO = 200  # Comando y Resultado son NVARCHAR(200)
ORIGENES = ("voz", "texto", "boton")
CONFIRMADA_POR = ("voz", "texto", "boton", "directa")

# None = aun no se sabe si la BD tiene las columnas de auditoria (db/06_auditoria_comandos.sql);
# True = no las tiene (se recuerda para no volver a intentarlo); False = las tiene.
_sin_columnas_de_auditoria = None
_sin_columnas_desde = 0.0
REINTENTO_SEG = 60      # la migracion pudo correrse con la app abierta: se vuelve a probar cada tanto
_reloj = time.monotonic


def _es_columna_inexistente(exc):
    """Solo ESTE error cae al INSERT anterior: cualquier otro error real de la BD se propaga."""
    return (bool(exc.args) and str(exc.args[0]) == "42S22") or "invalid column" in str(exc).lower()


def _las_columnas_existen():
    """COL_LENGTH no es NULL si la columna existe. Deben existir las DOS (06_auditoria_comandos.sql las agrega en
    lotes separados: con una sola el INSERT nuevo fallaria siempre). Si no se puede comprobar, se asume que existen:
    asi el error original se propaga en vez de apagar la auditoria por un 42S22 que quiza era de otra causa."""
    try:
        filas = query("SELECT COL_LENGTH('cam.ComandosVoz', 'Origen') AS Origen, "
                      "COL_LENGTH('cam.ComandosVoz', 'ConfirmadaPor') AS ConfirmadaPor")
    except pyodbc.Error:
        return True
    return bool(filas) and filas[0].get("Origen") is not None and filas[0].get("ConfirmadaPor") is not None


def registrar(id_usuario, comando, resultado, origen=None, confirmada_por=None):
    """Bitacora de comandos. `origen` (voz|texto|boton) y `confirmada_por` (voz|texto|boton|directa)
    son la auditoria de Jarvis; si la BD aun no tiene esas columnas se usa el INSERT de siempre."""
    global _sin_columnas_de_auditoria, _sin_columnas_desde
    if origen is not None and origen not in ORIGENES:
        raise ValueError(f"origen invalido: {origen!r}")
    if confirmada_por is not None and confirmada_por not in CONFIRMADA_POR:
        raise ValueError(f"confirmada_por invalido: {confirmada_por!r}")
    comando = comando[:_LARGO_MAXIMO]
    resultado = resultado[:_LARGO_MAXIMO] if resultado is not None else None

    if _sin_columnas_de_auditoria is True and _reloj() - _sin_columnas_desde >= REINTENTO_SEG:
        _sin_columnas_de_auditoria = None
    con_auditoria = (origen is not None or confirmada_por is not None) and _sin_columnas_de_auditoria is not True
    if con_auditoria:
        try:
            execute(_SQL_CON_AUDITORIA, (id_usuario, comando, resultado, origen, confirmada_por))
            _sin_columnas_de_auditoria = False
            return
        except pyodbc.Error as exc:
            if not _es_columna_inexistente(exc) or _las_columnas_existen():
                raise
            _sin_columnas_de_auditoria = True
            _sin_columnas_desde = _reloj()
    execute(_SQL_ANTERIOR, (id_usuario, comando, resultado))


def listar(limite=100):
    return query(
        "SELECT TOP (?) c.IdComando, u.NombreCompleto AS Usuario, c.Comando, c.Resultado, c.FechaHora "
        "FROM cam.ComandosVoz c LEFT JOIN cam.Usuarios u ON u.IdUsuario = c.IdUsuario "
        "ORDER BY c.FechaHora DESC",
        (limite,),
    )
