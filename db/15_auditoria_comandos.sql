----------------------------------------------------------------
---- PROYECTO CAM - Sistema Inteligente de Videovigilancia y Auditoria
---- 15_auditoria_comandos.sql : migracion para una BD ya creada con un
---- 01_schema.sql anterior. Agrega a cam.ComandosVoz la auditoria de Jarvis:
----   Origen        = como llego la orden (voz | texto | boton)
----   ConfirmadaPor = como se confirmo (voz | texto | boton | directa)
---- Ambas columnas admiten NULL (las filas anteriores no las tienen).
---- Seguro de re-ejecutar. La aplicacion funciona aunque este script no se
---- haya corrido (simplemente no guarda esos dos datos).
----------------------------------------------------------------

USE bd_cam_seguridad;
GO

IF COL_LENGTH(N'cam.ComandosVoz', N'Origen') IS NULL
    ALTER TABLE cam.ComandosVoz
        ADD Origen NVARCHAR(10) NULL
            CONSTRAINT CK_ComandosVoz_Origen CHECK (Origen IN (N'voz', N'texto', N'boton'));
GO

IF COL_LENGTH(N'cam.ComandosVoz', N'ConfirmadaPor') IS NULL
    ALTER TABLE cam.ComandosVoz
        ADD ConfirmadaPor NVARCHAR(10) NULL
            CONSTRAINT CK_ComandosVoz_ConfirmadaPor CHECK (ConfirmadaPor IN (N'voz', N'texto', N'boton', N'directa'));
GO
