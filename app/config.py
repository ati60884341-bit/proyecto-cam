import os

DB_SERVER = os.environ.get("CAM_DB_SERVER", "localhost")
DB_NAME = os.environ.get("CAM_DB_NAME", "bd_cam_seguridad")
DB_DRIVER = os.environ.get("CAM_DB_DRIVER", "ODBC Driver 18 for SQL Server")

CONNECTION_STRING = (
    f"DRIVER={{{DB_DRIVER}}};"
    f"SERVER={DB_SERVER};"
    f"DATABASE={DB_NAME};"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVIDENCIAS_DIR = os.path.join(BASE_DIR, "evidencias")
os.makedirs(EVIDENCIAS_DIR, exist_ok=True)

# BUFFER_SEGUNDOS = segundos que guarda la "maquina del tiempo" antes de un sabotaje
BUFFER_SEGUNDOS = 8
CAPTURA_FPS = 10
UMBRAL_SABOTAJE = 35.0
INTERVALO_FATIGA_SEG = 90
TOLERANCIA_FATIGA_SEG = 15

RUTA_CONFIG_JARVIS = os.path.join(BASE_DIR, "jarvis_config.json")   # alias de la palabra de activacion (calibracion)
RUTA_MODELO_AMENAZAS = os.path.join(BASE_DIR, "modelos", "amenazas_best.pt")
UMBRAL_CONFIANZA_AMENAZA = 0.5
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
