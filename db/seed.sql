-- Opciones iniciales del sistema sst-protegerips

INSERT INTO opciones (nombre, ruta_archivo, activa)
SELECT 'Diagnósticos de Condiciones de Salud', 'src/diagnosticos/cli.py', TRUE
WHERE NOT EXISTS (
    SELECT 1
    FROM opciones
    WHERE ruta_archivo = 'src/diagnosticos/cli.py'
);

INSERT INTO opciones (nombre, ruta_archivo, activa)
SELECT 'Profesiogramas', 'src/profesiogramas/cli.py', TRUE
WHERE NOT EXISTS (
    SELECT 1
    FROM opciones
    WHERE ruta_archivo = 'src/profesiogramas/cli.py'
);
