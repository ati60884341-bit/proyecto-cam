----------------------------------------------------------------
---- PROYECTO CAM - Sistema Inteligente de Videovigilancia y Auditoria
---- 17_camaras_perfil.sql : migracion para una BD ya creada.
---- Radar de camaras: cam.Camaras guarda lo que el radar descubre y lo que cada
---- camara sabe hacer, para que Jarvis se adapte a ella:
----   Modelo, Ip, Mac, Categoria (fija|ptz|camara|nvr|dvr|canal_dvr|desconocida),
----   Firmware, Acceso (completo|sin_credenciales|sin_onvif),
----   Capacidades (JSON: ptz, ptz_zoom, canales, perfiles...),
----   IdEquipoPadre y Canal (un canal de un DVR/NVR apunta a su equipo).
---- Ademas se quita el CHECK que limitaba Marca a cinco nombres (cualquier marca
---- entra) y se ensancha la columna. UrlConexion ya admite NULL (una camara
---- detectada y aun sin credenciales no tiene URL de video).
---- Seguro de re-ejecutar. La aplicacion funciona aunque este script no se haya
---- corrido (simplemente no guarda ni usa esos datos).
----------------------------------------------------------------

USE bd_cam_seguridad;
GO

-- el CHECK de Marca es anonimo (nombre generado por SQL Server): se busca por su columna
DECLARE @ck sysname = (
    SELECT TOP 1 cc.name
    FROM sys.check_constraints cc
    JOIN sys.columns c ON c.object_id = cc.parent_object_id AND c.column_id = cc.parent_column_id
    WHERE cc.parent_object_id = OBJECT_ID(N'cam.Camaras') AND c.name = N'Marca');
IF @ck IS NOT NULL
    EXEC(N'ALTER TABLE cam.Camaras DROP CONSTRAINT ' + N'[' + @ck + N']');
GO

IF COL_LENGTH(N'cam.Camaras', N'Marca') < 120
    ALTER TABLE cam.Camaras ALTER COLUMN Marca NVARCHAR(60) NOT NULL;
GO

IF COL_LENGTH(N'cam.Camaras', N'Modelo') IS NULL
    ALTER TABLE cam.Camaras ADD Modelo NVARCHAR(100) NULL;
GO
IF COL_LENGTH(N'cam.Camaras', N'Ip') IS NULL
    ALTER TABLE cam.Camaras ADD Ip NVARCHAR(45) NULL;
GO
IF COL_LENGTH(N'cam.Camaras', N'Mac') IS NULL
    ALTER TABLE cam.Camaras ADD Mac NVARCHAR(17) NULL;
GO
IF COL_LENGTH(N'cam.Camaras', N'Categoria') IS NULL
    ALTER TABLE cam.Camaras ADD Categoria NVARCHAR(12) NULL
        CONSTRAINT CK_Camaras_Categoria CHECK (Categoria IN (N'fija', N'ptz', N'camara', N'nvr', N'dvr', N'canal_dvr', N'desconocida'));
GO
IF COL_LENGTH(N'cam.Camaras', N'Firmware') IS NULL
    ALTER TABLE cam.Camaras ADD Firmware NVARCHAR(60) NULL;
GO
IF COL_LENGTH(N'cam.Camaras', N'Acceso') IS NULL
    ALTER TABLE cam.Camaras ADD Acceso NVARCHAR(16) NULL
        CONSTRAINT CK_Camaras_Acceso CHECK (Acceso IN (N'completo', N'sin_credenciales', N'sin_onvif'));
GO
IF COL_LENGTH(N'cam.Camaras', N'Capacidades') IS NULL
    ALTER TABLE cam.Camaras ADD Capacidades NVARCHAR(MAX) NULL;
GO
IF COL_LENGTH(N'cam.Camaras', N'IdEquipoPadre') IS NULL
    ALTER TABLE cam.Camaras ADD IdEquipoPadre INT NULL
        CONSTRAINT FK_Camaras_EquipoPadre REFERENCES cam.Camaras(IdCamara);
GO
IF COL_LENGTH(N'cam.Camaras', N'Canal') IS NULL
    ALTER TABLE cam.Camaras ADD Canal INT NULL;
GO
