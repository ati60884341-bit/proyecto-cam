----------------------------------------------------------------
---- PROYECTO CAM - Sistema Inteligente de Videovigilancia y Auditoria
---- 07_alias_zonas.sql : migracion para una BD ya creada.
---- Agrega cam.ZonaAlias: los nombres que el Administrador le da a cada
---- zona ("el deposito" para el Patio) y que Jarvis entiende ademas de los
---- sinonimos que ya trae de fabrica. Se guardan normalizados (minusculas,
---- sin tildes) y cada alias es unico en todo el sistema.
---- Seguro de re-ejecutar. La aplicacion funciona aunque este script no se
---- haya corrido (simplemente no hay alias configurados).
----------------------------------------------------------------

USE bd_cam_seguridad;
GO

IF OBJECT_ID(N'cam.ZonaAlias', N'U') IS NULL
    CREATE TABLE cam.ZonaAlias (
        IdAlias INT IDENTITY(1,1) PRIMARY KEY,
        IdZona  INT NOT NULL REFERENCES cam.Zonas(IdZona),
        Alias   NVARCHAR(40) NOT NULL CONSTRAINT UQ_ZonaAlias_Alias UNIQUE
    );
GO
