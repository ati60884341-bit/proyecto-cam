# -*- mode: python ; coding: utf-8 -*-
# Genera el .exe de ProyectoCAM. Uso: venv\Scripts\pyinstaller.exe CAM.spec
#
# Build en --onedir (una carpeta con el .exe y sus dependencias), no
# --onefile: arranca mas rapido y, si algo falla, es mucho mas facil ver
# que DLL o archivo de datos falta dentro de dist\ProyectoCAM\.

from PyInstaller.utils.hooks import collect_data_files

block_cipher = None

# mediapipe guarda sus modelos (.tflite, .binarypb, .pbtxt) mezclados con el
# codigo, dentro del propio paquete: no hay hook de pyinstaller-hooks-contrib
# para esto (se descontinuo), asi que se copian a mano. include_py_files=False
# evita duplicar los .py, que ya se empaquetan via el analisis de imports.
datas = collect_data_files("mediapipe", include_py_files=False)

# manuales ilustrados (pestana "Manuales"): se abren con el navegador del
# sistema vía app.config.MANUALES_DIR, que en el .exe apunta a sys._MEIPASS
datas += [("app/manuales/conectar_camaras.html", "app/manuales"),
          ("app/manuales/comandos_voz.html", "app/manuales"),
          ("app/manuales/conectar_red_dvr.html", "app/manuales")]

# fondo nocturno animado (splash, login, sidebar): via app.config.IMAGENES_DIR
# el .png es la version fija (sidebar, quieta por rendimiento) y el .gif es
# la animacion real (splash/login) - ver app/views/UI/fondo_nocturno.py
datas += [
    ("app/recursos/imagenes/fondo_nocturno.png", "app/recursos/imagenes"),
    ("app/recursos/imagenes/fondo_nocturno.gif", "app/recursos/imagenes"),
    ("app/recursos/imagenes/icono_cam.ico", "app/recursos/imagenes"),
    ("app/recursos/imagenes/plano_laboratorio.png", "app/recursos/imagenes"),
    # red neuronal de la IA de personas (NanoDet, OpenCV Zoo, Apache 2.0) - ver ia_personas.py
    ("app/recursos/modelos/nanodet.onnx", "app/recursos/modelos"),
]

# catalogo de huellas del radar y la clave publica con la que se verifican sus actualizaciones: app/deteccion/catalogo.py los
# lee junto a su propio archivo (en el .exe, dentro de sys._MEIPASS); sin ellos el radar no encuentra su catalogo
datas += [
    ("app/deteccion/datos/catalogo_huellas.json", "app/deteccion/datos"),
    ("app/deteccion/datos/clave_publica_catalogo.txt", "app/deteccion/datos"),
]

# definiciones de servicio ONVIF (wsdl/xsd) de onvif-zeep: viven en site-packages/wsdl, junto al paquete `onvif` (que las busca
# ahi); sin ellas toda llamada ONVIF del radar falla dentro del .exe aunque en desarrollo funcione
import os
import onvif
datas += [(os.path.join(os.path.dirname(os.path.dirname(onvif.__file__)), "wsdl"), "wsdl")]

# scripts que el programa ejecuta: para crear la base en un equipo nuevo (app/database/instalacion.py) y para
# actualizar la de una version anterior (app/database/migraciones.py)
datas += [(patron, "db") for patron in ("db/0[1267]_*.sql", "db/1[0-7]_*.sql")]

hiddenimports = [
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "PySide6.QtMultimedia",  # la sirena (alarma_service) la carga dentro de una funcion
]

a = Analysis(
    ["app/main.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ProyectoCAM",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon="app/recursos/imagenes/icono_cam.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ProyectoCAM",
)
