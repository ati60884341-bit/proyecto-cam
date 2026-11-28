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


def _es_columna_inexistente(exc):
    """Solo ESTE error cae al INSERT anterior: cualquier otro error real de la BD se propaga."""
    return (bool(exc.args) and str(exc.args[0]) == "42S22") or "invalid column" in str(exc).lower()


def registrar(id_usuario, comando, resultado, origen=None, confirmada_por=None):
    """Bitacora de comandos. `origen` (voz|texto|boton) y `confirmada_por` (voz|texto|boton|directa)
    son la auditoria de Jarvis; si la BD aun no tiene esas columnas se usa el INSERT de siempre."""
    global _sin_columnas_de_auditoria
    if origen is not None and origen not in ORIGENES:
        raise ValueError(f"origen invalido: {origen!r}")
    if confirmada_por is not None and confirmada_por not in CONFIRMADA_POR:
        raise ValueError(f"confirmada_por invalido: {confirmada_por!r}")
    comando = comando[:_LARGO_MAXIMO]
    resultado = resultado[:_LARGO_MAXIMO] if resultado is not None else None

    con_auditoria = (origen is not None or confirmada_por is not None) and _sin_columnas_de_auditoria is not True
    if con_auditoria:
        try:
            execute(_SQL_CON_AUDITORIA, (id_usuario, comando, resultado, origen, confirmada_por))
            _sin_columnas_de_auditoria = False
            return
        except pyodbc.Error as exc:
            if not _es_columna_inexistente(exc):
                raise
            _sin_columnas_de_auditoria = True
    execute(_SQL_ANTERIOR, (id_usuario, comando, resultado))


def listar(limite=100):
    return query(
        "SELECT TOP (?) c.IdComando, u.NombreCompleto AS Usuario, c.Comando, c.Resultado, c.FechaHora "
        "FROM cam.ComandosVoz c LEFT JOIN cam.Usuarios u ON u.IdUsuario = c.IdUsuario "
        "ORDER BY c.FechaHora DESC",
        (limite,),
    )
