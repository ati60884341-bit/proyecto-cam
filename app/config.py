import os
import sys

DB_SERVER = os.environ.get("CAM_DB_SERVER", "localhost")
DB_NAME = os.environ.get("CAM_DB_NAME", "bd_cam_seguridad")
DB_DRIVER = os.environ.get("CAM_DB_DRIVER", "ODBC Driver 18 for SQL Server")
DB_USER = os.environ.get("CAM_DB_USER")
DB_PASSWORD = os.environ.get("CAM_DB_PASSWORD")

if DB_USER:
    # autenticacion SQL (usuario/clave): para laptops que se conectan por red
    # a un SQL Server central sin estar en el mismo dominio de Windows que
    # el servidor (Trusted_Connection no funciona entre maquinas de dominios
    # distintos, o sin dominio). Se activa definiendo CAM_DB_USER/CAM_DB_PASSWORD.
    _autenticacion = f"UID={DB_USER};PWD={DB_PASSWORD or ''};"
else:
    # por defecto: autenticacion de Windows (sirve cuando la app y el SQL
    # Server estan en la misma PC, como en desarrollo o en una demo local)
    _autenticacion = "Trusted_Connection=yes;"



def cadena_de_conexion(servidor, base):
    return (
        f"DRIVER={{{DB_DRIVER}}};"
        f"SERVER={servidor};"
        f"DATABASE={base};"
        f"{_autenticacion}"
        "TrustServerCertificate=yes;"
    )


CONNECTION_STRING = cadena_de_conexion(DB_SERVER, DB_NAME)

if getattr(sys, "frozen", False):
    # empaquetado con PyInstaller: la carpeta del .exe puede estar en
    # Program Files (sin permiso de escritura sin ser administrador), asi
    # que las evidencias se guardan en una carpeta de datos del usuario
    BASE_DIR = os.path.join(os.environ["LOCALAPPDATA"], "ProyectoCAM")
    # recursos estaticos empaquetados (manuales, etc.): van dentro del propio
    # .exe/carpeta de PyInstaller, NO en BASE_DIR (que es de solo escritura
    # de datos del usuario) - sys._MEIPASS apunta ahi tanto en --onefile
    # como en --onedir
    RECURSOS_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RECURSOS_DIR = BASE_DIR

EVIDENCIAS_DIR = os.path.join(BASE_DIR, "evidencias")
os.makedirs(EVIDENCIAS_DIR, exist_ok=True)

MANUALES_DIR = os.path.join(RECURSOS_DIR, "app", "manuales")
IMAGENES_DIR = os.path.join(RECURSOS_DIR, "app", "recursos", "imagenes")

# BUFFER_SEGUNDOS = segundos que guarda la "maquina del tiempo" antes de un sabotaje
BUFFER_SEGUNDOS = 8
CAPTURA_FPS = 15  # lo que transmiten de verdad los DVR/NVR probados (a 10 se veia a saltos)
UMBRAL_SABOTAJE = 35.0
INTERVALO_FATIGA_SEG = 90
TOLERANCIA_FATIGA_SEG = 15

RUTA_CONFIG_JARVIS = os.path.join(BASE_DIR, "jarvis_config.json")   # alias de la palabra de activacion (calibracion)
RUTA_MODELO_AMENAZAS = os.path.join(BASE_DIR, "modelos", "amenazas_best.pt")
UMBRAL_CONFIANZA_AMENAZA = 0.5
# voz de Jarvis: Piper (davefx, CC0, Espana). Si el archivo no esta, habla con la voz de Windows
VOZ_RUTA_MODELO = os.path.join(BASE_DIR, "modelos", "voz", "es_ES-davefx-medium.onnx")
VOZ_VARIANTE = "es"       # "es": z/ce/ci=θ, ll=ʎ; "mx": seseo (para voces latinoamericanas)
VOZ_VELOCIDAD = 1.0       # menor = mas pausada
COOLDOWN_AMENAZA_SEG = 15.0
VENCIMIENTO_RECUADRO_SEG = 1.5
HILOS_TORCH_AMENAZA = 2

# Clases del dataset que SI cuentan como amenaza (ver docs/resultados/
# evaluacion_amenazas.md para la lista completa del dataset). "person" y
# "blunt object" se excluyen a proposito: cualquier persona frente a la
# camara no deberia disparar una incidencia critica.
CLASES_AMENAZA = {"pistol", "knife", "Rifle", "shot-gun", "submachine-gun", "Gunmen", "knife_attacker"}

OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODELO = "qwen2.5:1.5b-instruct"
OLLAMA_TIMEOUT_SEG = 60
# el modelo queda cargado en memoria 30 min tras cada uso: sin esto Ollama lo descarga a los 5 min y la primera
# pregunta paga la recarga (medido: 28.9 s)
OLLAMA_KEEP_ALIVE = "30m"
RESUMEN_HORAS_SIN_TURNO = 8
