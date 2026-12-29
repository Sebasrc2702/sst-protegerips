# sst-protegerips

Suite modular para el área de medicina laboral y SG-SST de **PROTEGER IPS**. Implementa una arquitectura desacoplada en tres capas:

- **`web/`** — Frontend Next.js 14 (App Router) + TypeScript + Tailwind CSS.
- **`api/`** — Backend FastAPI (Python 3.12) con `psycopg`, `pydantic`, `openpyxl`, `pandas`, `pdfplumber` y OCR opcional con `pytesseract`.
- **`db/`** — PostgreSQL 16 con esquema y semilla inicial (empresas, opciones, usuarios, auditoría).

La aplicación está orientada al procesamiento seguro de información clínica ocupacional (Habeas Data / Ley 1581 de 2012 / Resolución 1995 de 1999): los archivos Excel, PDF y DOCX se procesan **exclusivamente en memoria** y no se persisten historias clínicas ni sábanas en el disco ni en la base de datos. Solo se almacenan metadatos administrativos y trazas de auditoría.

---

## 1. Arquitectura general

```text
sst-protegerips/
├── api/                              # Backend FastAPI
│   ├── app/
│   │   ├── main.py                   # App, CORS, manejadores de error y endpoints REST
│   │   ├── config.py                 # Configuración por variables de entorno
│   │   ├── db.py                     # Conexión PostgreSQL y registrar_auditoria()
│   │   ├── schemas.py                # Modelos Pydantic de entrada/salida
│   │   └── services/
│   │       ├── auth_service.py       # Login, hash Werkzeug y token de sesión HMAC
│   │       ├── diagnosticos_service.py   # Análisis de sábanas EMO .xlsx/.xlsm en memoria
│   │       ├── hc_extractor_service.py   # Extractor PDF → fila TSV de 157 columnas
│   │       ├── profesiogramas_service.py # Motor de profesiogramas (Fases 1 a 4)
│   │       └── empresas_service.py       # Sincronización y gestión de empresas
│   ├── Dockerfile
│   ├── .dockerignore
│   └── requirements.txt
├── web/                              # Frontend Next.js
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx            # Layout raíz, fuentes y metadatos
│   │   │   ├── page.tsx              # Shell principal: sesión, navegación y vistas
│   │   │   └── globals.css           # Estilos base y tema oscuro
│   │   ├── components/
│   │   │   ├── LoginView.tsx         # Inicio de sesión
│   │   │   ├── Sidebar.tsx           # Empresa activa, módulos y administración
│   │   │   ├── DiagnosticosView.tsx  # Sábana EMO + pestaña del extractor PDF
│   │   │   ├── HcExtractorPanel.tsx  # Extractor de historias clínicas PDF → TSV
│   │   │   ├── ProfesiogramasView.tsx# Auditoría, GES y matriz de 15 columnas
│   │   │   ├── EmpresasView.tsx      # Listado, selección y edición de NIT
│   │   │   └── AuditoriaView.tsx     # Bitácora de eventos
│   │   └── lib/api.ts                # Cliente HTTP tipado contra NEXT_PUBLIC_API_URL
│   ├── Dockerfile                    # Build multi-etapa (Next.js standalone)
│   ├── next.config.mjs
│   ├── tailwind.config.ts
│   ├── postcss.config.mjs
│   ├── tsconfig.json
│   └── package.json
├── db/
│   ├── schema.sql                    # Tablas: empresas, opciones, usuarios, auditoria
│   └── seed.sql                      # Opciones iniciales (Diagnósticos y Profesiogramas)
├── src/                              # Respaldo legacy de CLI / Streamlit (no usado por compose)
├── requirements.txt                  # Dependencias legacy del respaldo src/
├── Dockerfile                        # Dockerfile legacy Streamlit (no usado por compose)
├── docker-compose.yml                # Servicios db (5433), api (8000), web (3000)
├── .env.example                      # Variables de entorno de ejemplo
├── .gitignore
└── README.md
```

> **Nota:** el archivo `docker-compose.yml` es la vía oficial de ejecución. El `Dockerfile` y `requirements.txt` de la raíz pertenecen al respaldo legacy basado en Streamlit (`src/`) y no se levantan con Compose.

### Stack y decisiones técnicas

| Capa | Tecnología | Detalle |
|------|-----------|---------|
| Frontend | Next.js 14.2, React 18, TypeScript 5.7, Tailwind CSS 3.4 | Tema oscuro, cliente `fetch` con `credentials: "include"`, build `output: "standalone"` |
| Backend | FastAPI, Uvicorn, Pydantic 2, psycopg 3 | Documentación OpenAPI en `/api/docs` |
| Procesamiento | openpyxl, pandas, pdfplumber, pytesseract | Excel sin ejecutar macros (`data_only=True, read_only=True`) |
| Base de datos | PostgreSQL 16 | Volumen persistente `pg_sst_data`, puerto host `5433` |
| Seguridad | Werkzeug (`generate_password_hash` / `check_password_hash`), HMAC-SHA256 | Sesión en cookie `HttpOnly` |
| Contenedores | Docker Compose | Red `sst_net`, healthcheck de PostgreSQL |

---

## 2. Puesta en marcha

### 2.1 Requisitos

- Docker Engine + Docker Compose v2.
- Puertos libres en el host: `5433` (PostgreSQL), `8000` (API) y `3000` (Web).

### 2.2 Configuración

1. Crea `.env` a partir de `.env.example` si aún no existe:

   ```bash
   cp .env.example .env
   ```

2. Ajusta en `.env` al menos las contraseñas y secretos (`PGPASSWORD`, `SESSION_SECRET`). Variables disponibles:

| Variable | Valor por defecto en Compose | Descripción |
|----------|------------------------------|-------------|
| `PGHOST` | `db` (API) / `localhost` (`.env.example`) | Host de PostgreSQL |
| `PGPORT` | `5432` dentro de Compose / `5433` en host | Puerto de PostgreSQL |
| `PGDATABASE` | `sst_protegerips` | Nombre de la base de datos |
| `PGUSER` | `postgres` | Usuario de PostgreSQL |
| `PGPASSWORD` | `postgres` | Contraseña de PostgreSQL |
| `SESSION_SECRET` | valor de desarrollo | Clave HMAC para firmar el token de sesión; **cámbiala en producción** |
| `SESSION_COOKIE_NAME` | `sst_session` | Nombre de la cookie de sesión (configurable solo vía código/entorno API) |
| `SESSION_MAX_AGE` | `28800` (8 h) | Vigencia de la sesión en segundos |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Orígenes permitidos separados por coma |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | URL pública del backend que consume el navegador |

### 2.3 Levantar los servicios

```bash
docker compose up -d --build --remove-orphans
```

- En el primer arranque con volumen nuevo, PostgreSQL ejecuta automáticamente `db/schema.sql` y `db/seed.sql` (montados en `/docker-entrypoint-initdb.d/`).
- El servicio `api` espera a que `db` esté `healthy`; `web` depende de `api`.
- El volumen `pg_sst_data` conserva los datos entre reinicios.

Verificación y logs:

```bash
docker compose ps
docker compose logs -f api web
```

Accesos:

- **Frontend (Next.js):** `http://localhost:3000`
- **Health check API:** `http://localhost:8000/api/health`
- **Swagger / OpenAPI:** `http://localhost:8000/api/docs`
- **PostgreSQL desde el host:** `localhost:5433`

> **Cambios de esquema:** `schema.sql` y `seed.sql` solo se ejecutan al inicializar un volumen vacío. Si ya tienes el volumen `pg_sst_data`, aplica manualmente las migraciones o recrea el volumen (esto borra los datos).

### 2.4 Crear el usuario inicial

La semilla no crea usuarios. Si el volumen `pg_sst_data` es nuevo, crea un usuario con contraseña hasheada por Werkzeug:

```bash
HASH=$(docker compose exec -T api python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('CAMBIAR_CLAVE'))")
docker compose exec -T db psql -U postgres -d sst_protegerips -c "INSERT INTO usuarios (nombre, password_hash, activo) VALUES ('admin', '$HASH', TRUE);"
```

Sustituye `CAMBIAR_CLAVE` por una contraseña robusta antes de ejecutar el comando.

### 2.5 Desarrollo local (opcional)

El frontend puede ejecutarse fuera de Docker con Node 20:

```bash
cd web
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

La API requiere Python 3.12 y `tesseract-ocr` instalado en el sistema para el OCR de `Sexo`; en ejecución local define `PGHOST=localhost` y `PGPORT=5433` (o inicia la API con las variables de Compose). Sin Tesseract el extractor sigue funcionando, pero puede devolver `Sexo` vacío en PDFs donde no aparezca en texto plano.

---

## 3. Modelo de datos

Definido en `db/schema.sql`:

| Tabla | Columnas | Uso |
|-------|----------|-----|
| `empresas` | `id` (identity), `nit` (`VARCHAR(32)`, `UNIQUE`, nullable), `razon_social` (`TEXT`), `creado_en` (`TIMESTAMPTZ`) | Empresas clientes/empleadoras detectadas en sábanas y profesiogramas |
| `opciones` | `id`, `nombre`, `ruta_archivo`, `activa` | Módulos activos mostrados en el Sidebar |
| `usuarios` | `id`, `nombre`, `password_hash`, `activo` | Usuarios del panel; `password_hash` generado con Werkzeug |
| `auditoria` | `id`, `usuario_id` (FK), `empresa_id` (FK nullable), `opcion_id` (FK), `tabla_afectada` | Bitácora de eventos administrativos/operativos |

`db/seed.sql` inserta dos opciones iniciales si no existen:

- **Diagnósticos de Condiciones de Salud** → `src/diagnosticos/cli.py`
- **Profesiogramas** → `src/profesiogramas/cli.py`

Las rutas son identificadores heredados que el frontend usa para enrutar la opción a `DiagnosticosView` o `ProfesiogramasView`. No se ejecutan scripts desde la API web.

### Criterios de auditoría

Los eventos se insertan en `auditoria` dentro de la transacción correspondiente mediante `registrar_auditoria(usuario_id, empresa_id, opcion_id, tabla_afectada)`:

- `tabla_afectada = "usuarios"` → inicio de sesión exitoso.
- `tabla_afectada = "empresas"` → creación/actualización de empresa y auto-registro desde archivos.
- `tabla_afectada = "opciones"` → uso de módulos: análisis/completar/descarga de sábana, extractor PDF y análisis de profesiogramas.

`opcion_id` toma el enviado por el cliente (`Form` o body) o, si falta, la primera opción activa (`get_default_opcion_id`). Si no existe ninguna opción, no se registra auditoría.

---

## 4. API REST

Base de datos de errores uniforme: todas las respuestas de error devuelven JSON limpio con `{"error": "mensaje"}` (validación: `{"error": "...", "campos": [...]}`). Los errores de PostgreSQL se registran en logs del servidor y responden `503` genérico sin exponer SQL ni tracebacks.

### 4.1 Autenticación y sesión

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `GET` | `/api/health` | No | `{"status": "ok"}` |
| `POST` | `/api/auth/login` | No | Body JSON `{nombre, password}`. Valida contra `usuarios` activos con `check_password_hash`, crea token HMAC-SHA256, setea cookie `HttpOnly`, `SameSite=Lax`, `max_age=SESSION_MAX_AGE` y registra auditoría en `usuarios`. |
| `POST` | `/api/auth/logout` | No | Elimina la cookie de sesión. |
| `GET` | `/api/auth/me` | Cookie | Devuelve `{user: {id, nombre}}` si la sesión es válida y el usuario sigue activo. |

El token de sesión es `base64url(payload_json).firma_hmac_sha256`; el payload incluye `uid`, `name` y `exp`. En cada petición protegida `get_current_user` valida firma, expiración y que el usuario continúe `activo = TRUE`.

### 4.2 Opciones, empresas y auditoría

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `GET` | `/api/opciones` | Cookie | Lista opciones activas ordenadas por `id`. |
| `GET` | `/api/empresas?nit=&...` | Cookie | Lista empresas. Con `nit` filtra por coincidencia parcial `ILIKE` en NIT o razón social; si hay exactamente un resultado registra auditoría `empresas`. |
| `POST` | `/api/empresas` | Cookie | Crea empresa (`nit` opcional, `razon_social` obligatoria). `409` si el NIT ya existe. |
| `PATCH` | `/api/empresas/{empresa_id}/nit` | Cookie | Actualiza el NIT de una empresa (`422` si vacío/ inválido, `409` si duplicado, `404` si no existe). Registra auditoría `empresas`. |
| `GET` | `/api/auditoria?tabla=&limit=` | Cookie | Lista eventos con joins a usuario, empresa y opción. `tabla` opcional; `limit` entre 1 y 500 (default 100). |

### 4.3 Diagnósticos de Condiciones de Salud

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `POST` | `/api/diagnosticos/analizar` | Cookie | `multipart/form-data`: `file` (`.xlsx`/`.xlsm`), `empresa_id` y `opcion_id` opcionales. Analiza la sábana en memoria, crea sesión temporal, sincroniza empresas detectadas y registra auditoría `opciones`. |
| `POST` | `/api/diagnosticos/completar` | Cookie | Body JSON `{session_key, row_index, valores, empresa_id?, opcion_id?}`. Completa solo columnas CORE vacías de la fila indicada, recalcula el resumen y audita si hubo cambios. |
| `GET` | `/api/diagnosticos/descargar/{session_key}` | Cookie | Descarga la sábana actualizada en memoria como `.xlsx` (`StreamingResponse`). |
| `POST` | `/api/diagnosticos/extraer-pdf` | Cookie | `multipart/form-data`: uno o varios `files` PDF, `empresa_id`, `opcion_id` y `session_key` opcionales. Extrae datos de historias clínicas y devuelve lote TSV alineado a 157 columnas; audita en `opciones`. |

**Sesiones de sábana en memoria**

- Se identifican con `session_key` aleatorio (`secrets.token_urlsafe(18)`), ligadas al `user_id`.
- Expiran por inactividad a los **3600 segundos** (`SESSION_TTL_SECONDS`) y se limpian al acceder a cualquier sesión.
- Viven en el proceso de la API: se pierden al reiniciar el contenedor y no se comparten entre múltiples workers.
- Si se envía `session_key` al extractor PDF, se usan los encabezados exactos de la sábana cargada para alinear el TSV; si no, se usan los encabezados por defecto de las 157 columnas (A..FA).

### 4.4 Profesiogramas

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `GET` | `/api/profesiogramas/estado` | Cookie | Estado del módulo y alcance de Fases 1 a 4. |
| `POST` | `/api/profesiogramas/analizar` | Cookie | `multipart/form-data`: uno o varios `files` (`.xlsx`, `.xlsm`, `.pdf`, `.docx`), `empresa_id`, `opcion_id`. Ejecuta el motor de análisis en memoria, sincroniza la empresa detectada y audita en `opciones`. |

---

## 5. Módulos funcionales

### 5.1 Autenticación y panel

- Pantalla de login (`LoginView`) con usuario y contraseña; en éxito se cargan opciones y empresas.
- `page.tsx` mantiene el estado de sesión, empresa activa, opciones y sección visible; al cerrar sesión limpia el estado local y llama a `/api/auth/logout`.
- `Sidebar` muestra:
  - **Empresa activa** (selector global; `Todas / sin seleccionar` permitido).
  - **Módulos operativos** provenientes de `opciones` (Diagnósticos, Profesiogramas, o cualquier opción adicional activa).
  - **Administración**: Empresas y Auditoría.
- Las vistas usan el tema oscuro definido en `tailwind.config.ts` (paleta slate/teal, fuentes Inter y JetBrains Mono).

### 5.2 Empresas

`empresas_service.sincronizar_empresas_desde_sabana` auto-registra empresas detectadas en archivos sin duplicados:

- Deduplica por NIT normalizado (sin espacios) y por razón social normalizada (minúsculas, sin tildes, espacios colapsados).
- Si una empresa existente tiene `nit IS NULL` y el archivo aporta un NIT no usado por otra empresa, lo completa automáticamente y audita `empresas`.
- Si el archivo no trae NIT, inserta la empresa con `nit = NULL` (el usuario puede completarlo luego desde `EmpresasView`).
- Evita repetir la misma empresa varias veces en el lote devuelto.

La vista `EmpresasView` permite buscar por NIT/razón social, seleccionar la empresa activa y capturar el NIT pendiente inline.

### 5.3 Diagnósticos de Condiciones de Salud (sábana EMO / DCS-INF-01)

Servicio: `api/app/services/diagnosticos_service.py`.

**Entrada y procesamiento**

- Acepta `.xlsx` y `.xlsm`; abre con `openpyxl` en modo `read_only` y `data_only=True` (no ejecuta macros).
- Toma la primera hoja activa, usa la primera fila como encabezados (rellena encabezados vacíos como `Col_N`) y construye un `DataFrame` en memoria.
- Detecta:
  - Columna de identificación (`Identificacion` y alias: `numero_identificacion`, `documento`, `cedula`, etc.).
  - Columnas **CORE** presentes en la sábana (identificación, nombres, sexo, edad, cargo, tipo/fecha de examen, peso, talla, IMC, diagnóstico, CIE10, concepto de aptitud, recomendaciones, etc.).
  - Columnas clínicas como todas las que no pertenecen a la cabecera administrativa básica.
  - Columnas 100 % vacías.
  - Posibles **corrimientos de cabecera**: fechas/ciudades/IPS/entidades en columnas de identificación/nombre/tipo de examen, valores numéricos donde no corresponde, etc.
- Clasifica cada fila no vacía como:
  - `incompleta_sin_examenes`: no tiene ningún dato clínico (o, si no hay columnas clínicas, todas las CORE están vacías).
  - `completa_clinica`: tiene al menos un dato clínico.
- Devuelve un resumen con totales, `id_col`, `core_columns`, `columnas_vacias`, `records` por fila (`row_index`, `fila_excel`, `orden`, `fecha`, `identificacion`, `tipo_examen`, `estado_clinico`, `core_vacias`, `fila_tsv`) y cadenas TSV listas para Excel:
  - `tsv_incompletas_completo`: filas incompletas con todas las columnas exactas de la sábana.
  - `tsv_claves_faltantes`: `Orden | Fecha | Identificacion | Tipo Examen | Faltantes`.
- Todos los valores TSV se limpian de saltos de línea, tabulaciones y espacios redundantes.
- Extrae además pares `(razon_social, nit)` de columnas de empresa/NIT para sincronizar `empresas`.

**Acciones en la UI**

- Cargar sábana y ver tarjetas de resumen (filas, huecos, completas, columnas vacías).
- Copiar TSV completo de filas incompletas o solo la clave de faltantes.
- Filtrar por Orden/Identificación/Tipo Examen y alternar “Solo filas sin exámenes (huecos)”.
- Seleccionar una fila para ver sus columnas CORE vacías y copiar su fila TSV.
- Descargar la sábana actualizada (`actualizado_<archivo>.xlsx`).
- La API expone además `POST /api/diagnosticos/completar` para completar únicamente campos CORE vacíos (nunca sobrescribe datos existentes; ignora columnas no CORE y valores vacíos).

**Privacidad:** no se escribe la sábana ni datos clínicos en disco ni en PostgreSQL; solo se guardan en RAM hasta expirar la sesión o reiniciar la API.

### 5.4 Extractor de Historias Clínicas (PDF → TSV de 157 columnas)

Servicio: `api/app/services/hc_extractor_service.py`, UI: `HcExtractorPanel` dentro de la pestaña “PDF” de `DiagnosticosView`.

**Pipeline en dos capas**

1. **Capa 1 (`capa_1_simedi`)** — extractor estructurado para plantillas SIMEDI (detectadas por marcadores como `SIMEDI`, `Sistema de Información Médica`, `Fecha y hora de realización del examen`, `Impresión Diagnóstica - CIE10`). Usa patrones regex específicos por campo.
2. **Capa 2 (`capa_2_generico`)** — respaldo genérico por sinónimos y patrones clínicos, sin API keys ni LLM.

**OCR liviano**

- Solo se ejecuta si la identificación es válida y `Sexo` quedó vacío tras extraer el texto plano.
- Recorta únicamente el tercio superior de la página 1, renderiza a 200 dpi y aplica Tesseract (`--psm 6`) con `pytesseract`.
- Si Tesseract no está disponible o falla, devuelve vacío sin interrumpir el proceso.

**Salida**

- `procesar_lote` devuelve columnas (las 157 por defecto A..FA o los encabezados exactos de la sábana cargada si coinciden en longitud), `campos_extraidos`, `encabezado_tsv`, `resultados` por archivo (`archivo`, `capa`, `datos`, `fila_tsv`), `bloque_tsv` consolidado y contadores `total_capa_1` / `total_capa_2`.
- Mapeo exacto a 157 columnas (`SABANA_FIELD_INDEX_MAP`): incluye Orden, Fecha, Identificación, nombres/apellidos, Sexo, Estado Civil, Escolaridad, Lateralidad, Fecha Nacimiento, Edad, Cargo, Tipo Examen, exámenes (Visiometría, Optometría, Audiometría, Espirometría, Electro, anexos osteomuscular/alturas/cardiovascular, médico ocupacional), Peso, Talla en metros, IMC y clasificación, hábitos, antecedentes, Osteomuscular, Diagnóstico principal, Concepto de aptitud, Recomendaciones, Tensión arterial, Frecuencia cardiaca, Empresa, Fecha examen, Lugar de nacimiento, CIE10, Estrato.

**Normalización estricta al catálogo corto de la sábana**

- Fechas → `YYYY-MM-DD`; `Edad` se calcula desde nacimiento vs. examen si falta.
- `Sexo` → `M` / `F`; Estado civil, Escolaridad, Lateralidad, Estrato y Concepto de aptitud a catálogos cerrados.
- Hábitos (`Actividad_Fisica`, `Accidentes_Trabajo`, `Enfermedades`) → `Si` / `No`; `Alcohol` y `Fuma` → `No Consumidor` / `Exconsumidor` / `Consumidor Actual`.
- Talla siempre en metros (convierte cm ≥ 80 a m); calcula IMC si hay peso y talla; clasificación `BAJO PESO / NORMAL / SOBREPESO / OBESIDAD`.
- `CIE10_Principal` se limpia a código válido; `Osteomuscular` usa por defecto `Caso Descartado` salvo hallazgo positivo explícito.
- **Anti-basura:** si la identificación no tiene al menos 5 dígitos, todos los campos se devuelven vacíos. Se exige identificar correctamente el documento para evitar filas corruptas.
- Exámenes se detectan únicamente dentro de la sección de exámenes realizados/complementarios y descartando negaciones (`NO APLICA`, `NO REALIZADO`, etc.).

**Privacidad:** los PDFs y datos extraídos se procesan solo en memoria; no se guardan PDFs ni datos clínicos crudos en disco ni en BD; la auditoría solo registra usuario/empresa/módulo.

### 5.5 Profesiogramas (Fases 1 a 4)

Servicio: `api/app/services/profesiogramas_service.py`, UI: `ProfesiogramasView`.

**Fase 1 — Carga multiarchivo y clasificación**

- Lote acumulativo de `.xlsx`, `.xlsm`, `.pdf` y `.docx`; el frontend conserva los archivos en cola y permite agregar más o quitar uno (re-analiza el lote completo).
- Clasificación automática de archivos por nombre/contenido: `Profesiograma`, `IPER / GTC 45`, `Perfil de cargo`, `Vacunación`, `Otro soporte`.
- Mapeo de pestañas Excel a categorías: `PRESENTACION`, `EXTRAORDINARIOS`, `INGRESO`, `PERIODICO`, `EGRESO`, `NOMENCLATURA`, `BIOFISICOS`, `VACUNAS`, `IPER` (o `OTRA`).
- Extracción de metadatos incluso en celdas combinadas: razón social, NIT, CIIU y nivel de riesgo.
- PDF con `pdfplumber`; DOCX con `zipfile` + XML estándar (sin dependencias externas).

**Fase 2 — Parser heurístico y tolerante**

- Localiza la fila de encabezado en las primeras 20 filas (busca `CARGO` y sinónimos).
- Soporta encabezados de una o dos filas (padre + subencabezado, p. ej. `Manipulación de alimentos → FF, KOH, COP`), rellenando padres combinados.
- Si la columna bajo `CARGO` contiene consecutivos numéricos (`1, 2, 3…`), usa la columna contigua como nombre real del cargo.
- Marcas de aplicabilidad flexibles: `X`, `SI`, `1/2/3`, `A/B/C`, `ANUAL`, `BIENAL`, `•`, `✓`, etc., ampliadas con los códigos detectados en la pestaña `NOMENCLATURA`.
- Normaliza nombres de exámenes con diccionario de sinónimos (`EMO`, `Audiometría`, `Énfasis Osteomuscular`, `Espirometría`, `Glucemia`, `Perfil Lipídico`, `Hemograma`, `Psicosensométrico`, `Frotis Faríngeo`, `KOH`, `Coprológico`, `Vacunación`, etc.) y separa ítems compuestos (`Separar_items` por `, ; / + |`).

**Fase 3 — Auditoría y conciliación**

Genera `hallazgos` con `tipo`, `severidad` (`alta`/`media`/`baja`), `origen` y `detalle`:

- `soporte_faltante`: ausencia de IPER/GTC 45 (alta), pestaña EGRESO (media), Vacunación (baja), o cargo sin exámenes marcados (media).
- `cargo_omitido`: cargos presentes en IPER/perfiles que faltan en el profesiograma; cargos en INGRESO omitidos en PERIÓDICO/EGRESO y viceversa.
- `cruce_fila`:
  - Duplicados de cargo en la misma hoja.
  - Discrepancias fuertes entre INGRESO y PERIÓDICO para un mismo cargo.
  - Posibles filas invertidas entre cargos (intercambio de baterías).
  - Cargo con perfil administrativo y exámenes de alto riesgo (alturas, confinados, espirometría, psicosensométrica).
  - EGRESO con más exámenes que INGRESO.
- `normativa_desactualizada`:
  - Res. 1409/2012 → Res. 4272/2021 (alturas).
  - Res. 2346/2007 → Res. 1843/2025 (evaluaciones médicas ocupacionales).
  - Res. 1111/2017 → Res. 0312/2019 (estándares mínimos SG-SST).
  - Decreto 1443/2014 → Decreto 1072/2015.
  - Umbral de post-incapacidad `< 30 días` (p. ej. 15 días) → `>= 30 días` según Res. 1843/2025.

**Fase 4 — Agrupación GES y salida**

- Agrupa cargos con la misma batería normalizada de exámenes (unión de INGRESO/PERIÓDICO/EGRESO) en grupos `GES-01`, `GES-02`, etc.
- Genera por grupo:
  - `matriz_15_col`: filas deterministas con las columnas `Cargo`, `Peligro / Riesgo`, `Actividad / Exposición`, `Efecto / Alteración`, `Objetivo del Examen`, `Examen / Paraclínico`, `Ingreso`, `Periódico`, `Egreso`, `Post-Incapacidad`, `Periodicidad / Criterio`, `Marco Normativo`, `Justificación Técnica / Médica`, `Proyección Probabilística`, `Observación / Dictamen`. Las reglas de Egreso/Post-Incapacidad y metadatos por examen están embebidas en el servicio.
  - `matriz_tsv`: matriz lista para pegar en Excel (15 columnas).
  - `paquete_gemini`: JSON compacto con metadata, grupo GES, cargos, batería, hallazgos relevantes y filas de matriz para usarse como contexto de una skill externa (no se llama a ninguna API de LLM).
- La UI permite filtrar hallazgos por tipo, seleccionar un grupo GES, ver la matriz y copiar matriz TSV o paquete Gemini.
- Nota: la columna `Proyección Probabilística` se entrega con texto pendiente (`Pendiente redacción externa (Fase 4/5)`); el resto de la matriz es determinista.

**Privacidad:** todo el análisis ocurre en memoria; el servicio no persiste archivos ni datos crudos. Solo se sincronizan metadatos de empresa detectados (razón social/NIT) y auditoría.

### 5.6 Auditoría

`AuditoriaView` consulta `/api/auditoria` (hasta 200 eventos), permite filtrar por tabla afectada (`usuarios`, `empresas`, `opciones`) y buscar por usuario, NIT, razón social, módulo o tabla. Si una empresa no tiene NIT, se muestra la etiqueta “NIT pendiente”.

---

## 6. Seguridad y cumplimiento

- **Credenciales:** nunca se guardan en texto plano; `usuarios.password_hash` se valida con `werkzeug.security.check_password_hash`. Para crear o cambiar claves usa `generate_password_hash`.
- **Sesión:** cookie `HttpOnly`, `SameSite=Lax`, firmada con HMAC-SHA256 y con expiración (`SESSION_MAX_AGE`). En este repositorio `secure=False` en la cookie (pensado para HTTP local); en producción sobre HTTPS debe habilitarse `secure=True` y fijar un `SESSION_SECRET` aleatorio largo.
- **CSRF/CORS:** CORS restringido a `CORS_ORIGINS` con credenciales; las peticiones usan cookie `SameSite=Lax`. Si se despliega en dominios cruzados, revisa política de cookies/CORS.
- **Errores:** manejadores globales para `HTTPException`, errores de validación (`422`), errores de `psycopg` (`503`) y excepciones no controladas (`500`) sin exponer trazas ni SQL.
- **Habeas Data / Res. 1995 de 1999:**
  - Sábanas Excel, PDFs, DOCX e historias clínicas se procesan en memoria (no se escriben a disco ni a BD).
  - No se registran datos clínicos en la tabla `auditoria`.
  - `.gitignore` excluye `.env`, archivos Excel/CSV/PDF y directorios `data/`.
  - Los contenedores `.dockerignore` excluyen datos sensibles y cachés.
- **Validaciones de archivo:** extensión y contenido no vacío antes de procesar; respuestas `400` con mensajes claros para formatos no soportados o archivos corruptos.

---

## 7. Flujos de uso típicos

1. **Autenticarse** en `http://localhost:3000` con un usuario activo.
2. **(Opcional) Seleccionar empresa activa** en el Sidebar o dejarla sin seleccionar para que se detecte desde el archivo.
3. **Diagnósticos → Sábana EMO (.xlsx/.xlsm):**
   - Cargar la sábana.
   - Revisar resumen, filtrar huecos y copiar TSV o descargar `.xlsx` actualizado.
   - Las empresas del archivo se registran/actualizan automáticamente y aparecen en `Empresas`.
4. **Diagnósticos → Extractor de Historias Clínicas:**
   - Cargar uno o varios PDFs.
   - Revisar filas (priorizar las marcadas “Capa 2 · Revisar”), expandir para ver campos y copiar fila o lote TSV.
5. **Profesiogramas:**
   - Cargar profesiograma + IPER/GTC 45 + perfiles de cargo + vacunación (según disponibilidad).
   - Revisar metadata, pestañas mapeadas y hallazgos por severidad.
   - Seleccionar grupo GES, copiar matriz TSV de 15 columnas o paquete Gemini.
6. **Empresas:** completar NITs pendientes y seleccionar la empresa activa.
7. **Auditoría:** revisar la trazabilidad de accesos y operaciones.

---

## 8. Solución de problemas

| Síntoma | Causa probable / solución |
|---------|---------------------------|
| `api` no arranca o responde `503` en operaciones | PostgreSQL aún no está listo o credenciales incorrectas. Revisa `docker compose logs api db` y que `PGUSER`/`PGPASSWORD`/`PGDATABASE` coincidan con el volumen creado. |
| No aparecen cambios en tablas tras editar `db/schema.sql` | El volumen `pg_sst_data` ya existe y los scripts init solo corren en un volumen vacío. Aplica migración manual o recrea el volumen (borra datos). |
| Login responde “Credenciales inválidas o usuario inactivo” | No existe el usuario, `activo = FALSE` o el hash no fue generado con Werkzeug. Verifica `SELECT id, nombre, activo FROM usuarios;`. |
| Error de conexión desde el navegador | `NEXT_PUBLIC_API_URL` debe ser accesible desde el navegador del usuario (no `http://api:8000`) y `CORS_ORIGINS` debe incluir el origen del frontend. |
| Error CORS o cookie no enviada | El frontend debe llamar a la API con `credentials: "include"` (ya incluido en `web/src/lib/api.ts`) y ambos deben usar orígenes permitidos. |
| “Sesión de sábana expirada o no encontrada” | La sesión en memoria superó 3600 s de inactividad, se reinició la API o el `session_key` pertenece a otro usuario. Vuelve a cargar el `.xlsx`. |
| `Sexo` vacío en PDFs escaneados | Tesseract no está instalado o el texto no es legible en el tercio superior de la página 1. En Docker se instala `tesseract-ocr`; en local instálalo en el sistema. |
| Excel no se procesa | Debe ser `.xlsx`/`.xlsm` válido y no cifrado; los `.xls` antiguos no están soportados. Para profesiogramas también se admiten `.pdf` y `.docx`. |
| Puerto ocupado | Cambia los mapeos de `docker-compose.yml` (`5433`, `8000`, `3000`) o detén el proceso que ocupa el puerto. |
| Sesiones inconsistentes con varios workers de Uvicorn | Las sesiones de sábana y de extracción viven en memoria del proceso. Usa un solo worker o implementa almacenamiento compartido (Redis) si escalas horizontalmente. |

---

## 9. Limitaciones y notas de evolución

- No hay suite de pruebas automatizadas en el repositorio.
- No se define límite de tamaño de archivo en FastAPI/Next.js; para producción conviene configurar límites de subida y timeout del proxy.
- Las sesiones de sábana en memoria impiden escalar la API horizontalmente sin un almacén compartido.
- El respaldo legacy en `src/`, el `Dockerfile` y el `requirements.txt` de la raíz corresponden a la interfaz anterior basada en Streamlit y no se usan en `docker-compose.yml`; `src/core/launcher.py` hace referencia a `src.auth.auth`, módulo no presente en el árbol actual.
- Para producción: habilitar `secure=True` en la cookie de sesión, usar HTTPS, rotar `SESSION_SECRET` y contraseñas de base de datos, y considerar expiración/limpieza de registros de auditoría según política institucional.
