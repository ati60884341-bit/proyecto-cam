# CAM crea su base de datos en una computadora nueva

Fecha: 15 dic 2026. Tamaño: cambio pequeño.

## Para qué

Entregar CAM a otra persona sin que tenga que abrir SQL ni escribir comandos.

## Objetivo

Con SQL Server ya instalado, abrir CAM por primera vez basta: se crea la base, se define la clave del administrador y se entra.

**No entra:** instalar SQL Server (posible segundo paso), configurar un servidor central por red, cambiar instalaciones que ya funcionan.

**No debe pasar:** borrar o modificar una base que ya existe; dejar usuarios con claves conocidas; dejar una base a medias que impida reintentar.

## Formas consideradas

| Forma | A favor | En contra |
|---|---|---|
| A. El programa crea la base | Errores claros, se puede probar | SQL Server se instala a mano |
| B. La crea el instalador | Queda lista al instalar | Frágil; el instalador no pide administrador y explica mal los errores |
| C. A + SQL Server dentro del instalador | Un solo archivo | Instalador mucho más grande y con permisos de administrador |

**Elegida: A**, con pantalla de primer administrador.

## Comportamiento

Al abrir, antes del login:

1. **Servidor.** Si hay `CAM_DB_SERVER`, se usa ese. Si no, se prueba `localhost` y luego `localhost\SQLEXPRESS`; el que responda sirve para toda la sesión.
2. **Sin servidor:** mensaje que dice que hace falta SQL Server Express, de dónde bajarlo, y permite reintentar o salir.
3. **Base inexistente** (y sin `CAM_DB_USER`): se crea. Las tablas y datos se cargan en una sola transacción, solo si la base no tiene ninguna tabla: si algo falla queda vacía, se muestra el error y el siguiente intento la completa. El programa nunca borra una base.
4. **Sin ningún usuario:** pantalla "Crear administrador" (nombre, usuario, clave dos veces; mínimo 8 caracteres). Cerrarla sale del programa.
5. Login de siempre.

Con `CAM_DB_USER` (equipo conectado a un servidor central) no se crea nada.

## Contenido de una base nueva

- Tablas, disparadores y cambios de los scripts `db/01`, `02`, `06`, `07`, `10` a `17`.
- Zonas: Ingreso, Patio, Pasillo, Recepcion, Almacen, Oficina principal, Entrada trasera, Cochera.
- Una cámara: la webcam de la computadora, en Ingreso.
- Ningún usuario, ninguna cámara de ejemplo.

## Restricciones

- Los scripts son los mismos que se ejecutan a mano y viajan dentro del programa. El bloque de `01_schema.sql` que borra la base **nunca** se ejecuta desde el programa.
- `db/05` (acceso por red) sigue siendo manual.
- Sin dependencias nuevas.

## Queda a criterio de quien lo programe

Estructura interna, textos de los mensajes y apariencia de la pantalla (mismo estilo del login).

## Cómo se comprueba

Pruebas automáticas, y una creación real desde cero en una base descartable, verificando que la base existente no se toca. El README se actualiza.
