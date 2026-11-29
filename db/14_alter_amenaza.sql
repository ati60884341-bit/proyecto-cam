----------------------------------------------------------------
---- PROYECTO CAM - Sistema Inteligente de Videovigilancia y Auditoria
---- 14_alter_amenaza.sql : migracion para una BD ya creada con 01_schema.sql
---- y 02_triggers.sql previos (agrega 'Amenaza' como tipo de incidencia
---- protegido por la cadena de custodia). Seguro de re-ejecutar.
----------------------------------------------------------------

USE bd_cam_seguridad;
GO

----------------------------------------------------------------
---- 1) reemplazar el CHECK constraint de cam.Incidencias.Tipo
----------------------------------------------------------------
DECLARE @nombre_constraint NVARCHAR(128);

SELECT @nombre_constraint = cc.name
FROM sys.check_constraints AS cc
INNER JOIN sys.columns AS col
    ON col.object_id = cc.parent_object_id AND col.column_id = cc.parent_column_id
WHERE cc.parent_object_id = OBJECT_ID(N'cam.Incidencias')
  AND col.name = N'Tipo';

IF @nombre_constraint IS NOT NULL
BEGIN
    DECLARE @sql NVARCHAR(MAX) = N'ALTER TABLE cam.Incidencias DROP CONSTRAINT ' + QUOTENAME(@nombre_constraint) + N';';
    EXEC sp_executesql @sql;
END
GO

ALTER TABLE cam.Incidencias
ADD CONSTRAINT CK_Incidencias_Tipo
CHECK (Tipo IN (N'Sabotaje', N'Panico', N'Fatiga', N'Manual', N'ComandoVoz', N'Amenaza', N'Simulacro'));
GO

----------------------------------------------------------------
---- 2) re-crear el trigger 2 (cam.trg_RegistroNuevaIncidencia) con
---- 'Amenaza' incluida junto a 'Panico' -- idempotente (CREATE OR ALTER)
----------------------------------------------------------------
CREATE OR ALTER TRIGGER cam.trg_RegistroNuevaIncidencia
ON cam.Incidencias
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO cam.AlertasPanico (IdIncidencia, IdZona, BloqueoBorrado)
    SELECT
        i.IdIncidencia,
        i.IdZona,
        1
    FROM inserted AS i
    WHERE i.Tipo IN (N'Panico', N'Amenaza');
END;
GO
