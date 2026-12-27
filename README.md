# sst-protegerips

Suite modular para el área de medicina laboral y SG-SST de PROTEGER IPS, enfocada en diagnósticos de condiciones de salud, profesiogramas y trazabilidad por empresa (`NIT`) en PostgreSQL.

## Módulos y alcance
- **Diagnósticos de condiciones de salud:** Depuración de sábanas EMO, detección de vacíos para apoyo de carga desde historias clínicas y consolidación estadística alineada a `DCS-INF-01` (Decreto 1072/2015, Res. 0312/2019, Res. 1843/2025 y custodia de HCO bajo Res. 1995/1999).
- **Profesiogramas:** Definición y gestión de perfiles por cargo, riesgos y exigencias de exámenes/anexos.
- **Registro dinámico de opciones:** Tabla `opciones` con `ruta_archivo` y estado (`activa`) para sumar nuevas herramientas sin rehacer el núcleo.
- **Control de acceso y auditoría:** Validación de usuarios (`usuarios`) y bitácora mínima (`auditoria`) vinculada a usuario, empresa (`NIT`) y opción.

## Estructura del repositorio
```text
sst-protegerips/
├── db/
│   └── schema.sql              # Tablas: empresas, opciones, usuarios, auditoria
├── src/
│   ├── auth/                   # Login y validación de contraseñas
│   ├── core/                   # Conexión PostgreSQL, limpieza y reglas comunes
│   ├── diagnosticos/           # Parser de sábana, vacíos y generación de agregados
│   └── profesiogramas/         # Módulo de profesiogramas por cargo
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
