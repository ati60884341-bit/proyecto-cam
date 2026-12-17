# CAM crea su base: plan

Diseño: `docs/superpowers/specs/2026-12-15-crear-base-design.md`. Ejecución: en la misma sesión, pruebas primero.

1. `app/database/instalacion.py`: `preparar()` elige servidor (primero el que ya tiene la base), crea la base si no existe y la llena **en una sola transacción** solo si no tiene ninguna tabla. Lanza `SinServidor`. `hay_usuarios()`.
2. `app/views/UI/dialogo_primer_admin.py`: `DialogoPrimerAdmin` (clave de 8 o más, repetida).
3. `app/controllers/arranque_controller.py`: `preparar_arranque(ventana) -> bool`; `app/main.py` lo llama al cerrar la animación.
4. `app/config.py` y `conexion_bd.py`: la cadena de conexión se lee al conectar, para poder cambiar de servidor.
5. `CAM.spec` incluye los scripts 01, 02, 06, 07 y 10 a 17; `README.md` se actualiza.
6. Prueba real desde cero en una base descartable.
