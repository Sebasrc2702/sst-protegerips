"""Lógica de dominio para Diagnósticos de Condiciones de Salud (sábana EMO / DCS-INF-01).

Procesa archivos `.xlsx` exclusivamente en memoria para cumplir con Habeas Data
y Resolución 1995 de 1999 (sin persistir historias clínicas ni sábanas en disco ni BD).
"""

from __future__ import annotations

import io
import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional

import openpyxl
import pandas as pd

CORE_COLUMNS_NORMALIZED: set[str] = {
    "identificacion",
    "tipo_documento",
    "nombre",
    "nombres",
    "apellidos",
    "nombre_completo",
    "sexo",
    "genero",
    "edad",
    "fecha_nacimiento",
    "estado_civil",
    "escolaridad",
    "cargo",
    "area",
    "ciudad",
    "sede",
    "antiguedad",
    "tipo_examen",
    "fecha_examen",
    "peso",
    "talla",
    "imc",
    "clasificacion_imc",
    "tension_arterial",
    "fuma",
    "tabaquismo",
    "alcohol",
    "actividad_fisica",
    "diagnostico",
    "diagnostico_principal",
    "diagnosticos",
    "cie10",
    "cie_10",
    "concepto",
    "concepto_aptitud",
    "aptitud",
    "recomendaciones",
    "restricciones",
    "sistemas_vigilancia",
    "sve",
    "observaciones",
}

# Columnas de cabecera administrativa básica (no constituyen información clínica ni exámenes).
HEADER_BASIC_NORMALIZED: set[str] = {
    "orden",
    "nro_orden",
    "no_orden",
    "numero_orden",
    "consecutivo",
    "item",
    "fecha",
    "fecha_orden",
    "fecha_examen",
    "fecha_atencion",
    "fecha_evaluacion",
    "identificacion",
    "numero_identificacion",
    "nro_identificacion",
    "tipo_documento",
    "tipo_doc",
    "documento",
    "numero_documento",
    "cedula",
    "nombre",
    "nombres",
    "primer_nombre",
    "segundo_nombre",
    "apellido",
    "apellidos",
    "primer_apellido",
    "segundo_apellido",
    "nombre_completo",
    "nombres_y_apellidos",
    "apellidos_y_nombres",
    "paciente",
    "trabajador",
    "tipo_examen",
    "tipo_de_examen",
    "tipo_evaluacion",
    "clase_examen",
    "empresa",
    "razon_social",
    "nit",
    "subempresa",
    "centro_costo",
    "ciudad",
    "municipio",
    "sede",
    "ips",
    "ips_atiende",
    "prestador",
    "estado",
}

ID_COLUMN_CANDIDATES: tuple[str, ...] = (
    "identificacion",
    "numero_identificacion",
    "nro_identificacion",
    "documento",
    "numero_documento",
    "cedula",
)

ORDEN_COLUMN_CANDIDATES: tuple[str, ...] = (
    "orden",
    "nro_orden",
    "no_orden",
    "numero_orden",
    "consecutivo",
)

FECHA_COLUMN_CANDIDATES: tuple[str, ...] = (
    "fecha",
    "fecha_examen",
    "fecha_orden",
    "fecha_atencion",
    "fecha_evaluacion",
)

TIPO_EXAMEN_COLUMN_CANDIDATES: tuple[str, ...] = (
    "tipo_examen",
    "tipo_de_examen",
    "tipo_evaluacion",
    "clase_examen",
)

EMPRESA_COLUMN_CANDIDATES: tuple[str, ...] = (
    "empresa",
    "razon_social",
    "cliente",
    "empleador",
    "compania",
)

NIT_COLUMN_CANDIDATES: tuple[str, ...] = (
    "nit",
    "nit_empresa",
    "nit_cliente",
    "documento_empresa",
)

NOMBRE_COLUMN_CANDIDATES: tuple[str, ...] = (
    "nombre_completo",
    "nombres_y_apellidos",
    "apellidos_y_nombres",
    "nombre",
    "nombres",
    "primer_nombre",
    "segundo_nombre",
    "apellido",
    "apellidos",
    "primer_apellido",
    "segundo_apellido",
    "paciente",
)

LONG_TEXT_KEYWORDS: tuple[str, ...] = (
    "diagnostico",
    "recomendacion",
    "restriccion",
    "observacion",
    "antecedente",
    "concepto",
)

# Patrones para detectar corrimiento de columnas en la cabecera (ciudad / IPS / fechas / números).
_IPS_ENTITY_RE = re.compile(
    r"\b(?:IPS|PROTEGER|CLINICA|HOSPITAL|CENTRO\s+MEDICO|SALUD\s+OCUPACIONAL|"
    r"MEDILABORAL|COLMEDICOS|SIMEDI|S\.?A\.?S\.?|LTDA|E\.?S\.?P\.?|FUNDACION)\b",
    re.IGNORECASE,
)

_CIUDADES_CO_RE = re.compile(
    r"\b(?:BOGOTA|MEDELLIN|CALI|BARRANQUILLA|CARTAGENA|BUCARAMANGA|PEREIRA|"
    r"MANIZALES|ARMENIA|IBAGUE|CUCUTA|VILLAVICENCIO|SANTA\s+MARTA|NEIVA|PASTO|"
    r"MONTERIA|VALLEDUPAR|POPAYAN|TUNJA|SINCELEJO|SOACHA|ENVIGADO|ITAGUI|BELLO|"
    r"CHIA|PALMIRA|FLORIDABLANCA|YOPAL|RIOHACHA|QUIBDO|FLORENCIA|ARMENIA)\b",
    re.IGNORECASE,
)

_EXAM_TYPE_VALID_RE = re.compile(
    r"\b(?:INGRESO|PRE[\-\s]?INGRESO|PERIODIC[OA]|EGRESO|RETIRO|POST[\-\s]?INCAPACIDAD|"
    r"REUBICACION|ALTURAS|CONFINADOS|MANIPULACION|CONDUCTOR|CAMBIO|SEGUIMIENTO|"
    r"OCUPACIONAL|EMO|REINTEGRO|ESPECIAL)\b",
    re.IGNORECASE,
)

_DATE_LIKE_RE = re.compile(r"^\d{2,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4}(?:\s+\d{2}:\d{2}(?::\d{2})?)?$")
_PURE_NUMERIC_RE = re.compile(r"^\d[\d\.\-\s]{3,}$")

SESSION_TTL_SECONDS = 3600


@dataclass
class WorkbookSession:
    user_id: int
    filename: str
    df: pd.DataFrame
    id_col: str
    core_columns: list[str]
    updated_at: float


_STORE_LOCK = threading.Lock()
_WORKBOOK_STORE: dict[str, WorkbookSession] = {}


def normalize_name(text: str) -> str:
    """Normaliza un nombre de columna (minúsculas, sin tildes, guiones bajos)."""
    decomposed = unicodedata.normalize("NFKD", str(text).strip().lower())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return "_".join(without_accents.replace("-", " ").replace("/", " ").split())


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_empty_value(value: Any) -> bool:
    """Determina si una celda está vacía."""
    if value is None or pd.isna(value):
        return True
    return str(value).strip() == ""


def limpiar_celda_tsv(value: Any) -> str:
    """Limpia un valor para TSV sin saltos de línea ni tabulaciones internas."""
    if is_empty_value(value):
        return ""
    texto = str(value).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return re.sub(r"\s+", " ", texto).strip()


def _find_first_col(columns: list[str], candidates: tuple[str, ...]) -> Optional[str]:
    normalized_map = {normalize_name(col): col for col in columns}
    for candidate in candidates:
        if candidate in normalized_map:
            return normalized_map[candidate]
    return None


def find_id_column(columns: list[str]) -> str:
    """Identifica la columna de `Identificacion` en la sábana."""
    for col in columns:
        if col == "Identificacion":
            return col
    found = _find_first_col(columns, ID_COLUMN_CANDIDATES)
    return found if found is not None else columns[0]


def detect_core_columns(columns: list[str], id_col: str) -> list[str]:
    """Detecta las columnas CORE presentes en la sábana."""
    matched = [
        col
        for col in columns
        if col != id_col and normalize_name(col) in CORE_COLUMNS_NORMALIZED
    ]
    if matched:
        return matched
    return [col for col in columns if col != id_col]


def _detect_clinical_columns(columns: list[str]) -> list[str]:
    """Retorna columnas que representan exámenes/clínica/diagnósticos (fuera de cabecera básica)."""
    return [col for col in columns if normalize_name(col) not in HEADER_BASIC_NORMALIZED]


def _detectar_corrimiento_cabecera(
    row: pd.Series,
    id_col: str,
    tipo_examen_col: Optional[str],
    nombre_cols: list[str],
) -> list[str]:
    """Detecta posibles corrimientos de columnas en la cabecera (ciudad/IPS/fechas mezcladas)."""
    motivos: list[str] = []

    id_val = limpiar_celda_tsv(row[id_col])
    if id_val:
        if _DATE_LIKE_RE.match(id_val):
            motivos.append(f"Fecha detectada en '{id_col}': {id_val}")
        elif _IPS_ENTITY_RE.search(_strip_accents(id_val)) or _CIUDADES_CO_RE.search(_strip_accents(id_val)):
            motivos.append(f"Ciudad/IPS detectada en '{id_col}': {id_val}")
    else:
        motivos.append(f"Sin valor en '{id_col}' (posible desplazamiento de columna)")

    for ncol in nombre_cols:
        val = limpiar_celda_tsv(row[ncol])
        if not val:
            continue
        val_plain = _strip_accents(val)
        if _IPS_ENTITY_RE.search(val_plain):
            motivos.append(f"Posible IPS/entidad en '{ncol}': {val}")
        elif _CIUDADES_CO_RE.search(val_plain):
            motivos.append(f"Posible ciudad en '{ncol}': {val}")
        elif _DATE_LIKE_RE.match(val):
            motivos.append(f"Fecha detectada en '{ncol}': {val}")
        elif _PURE_NUMERIC_RE.match(val):
            motivos.append(f"Valor numérico en '{ncol}': {val}")

    if tipo_examen_col:
        tipo_val = limpiar_celda_tsv(row[tipo_examen_col])
        if tipo_val:
            tipo_plain = _strip_accents(tipo_val)
            if _IPS_ENTITY_RE.search(tipo_plain):
                motivos.append(f"Posible IPS/entidad en '{tipo_examen_col}': {tipo_val}")
            elif _CIUDADES_CO_RE.search(tipo_plain):
                motivos.append(f"Posible ciudad en '{tipo_examen_col}': {tipo_val}")
            elif _DATE_LIKE_RE.match(tipo_val):
                motivos.append(f"Fecha detectada en '{tipo_examen_col}': {tipo_val}")
            elif _PURE_NUMERIC_RE.match(tipo_val):
                motivos.append(f"Valor numérico en '{tipo_examen_col}': {tipo_val}")
            elif not _EXAM_TYPE_VALID_RE.search(tipo_plain) and len(tipo_plain.split()) >= 2:
                motivos.append(
                    f"Valor atípico en '{tipo_examen_col}' (revisar corrimiento): {tipo_val}"
                )

    return motivos


def _cleanup_expired_locked() -> None:
    now = time.time()
    expired = [
        key
        for key, session in _WORKBOOK_STORE.items()
        if now - session.updated_at > SESSION_TTL_SECONDS
    ]
    for key in expired:
        _WORKBOOK_STORE.pop(key, None)


def _build_summary_payload(session_key: str, session: WorkbookSession) -> dict[str, Any]:
    df = session.df
    columns = [str(c) for c in df.columns]
    id_col = session.id_col
    core_cols = session.core_columns

    orden_col = _find_first_col(columns, ORDEN_COLUMN_CANDIDATES)
    fecha_col = _find_first_col(columns, FECHA_COLUMN_CANDIDATES)
    tipo_examen_col = _find_first_col(columns, TIPO_EXAMEN_COLUMN_CANDIDATES)
    nombre_cols = [col for col in columns if normalize_name(col) in set(NOMBRE_COLUMN_CANDIDATES)]
    clinical_cols = _detect_clinical_columns(columns)

    total_filas = int(len(df))
    ids_series = df[id_col].dropna().map(lambda v: str(v).strip())
    identificaciones_unicas = int(ids_series[ids_series != ""].nunique())
    columnas_vacias = [col for col in columns if df[col].map(is_empty_value).all()]

    records: list[dict[str, Any]] = []
    incompletas_tsv_rows: list[str] = []
    claves_faltantes_rows: list[str] = [
        "Orden\tFecha\tIdentificacion\tTipo Examen\tFaltantes"
    ]

    total_completas = 0
    total_incompletas = 0
    total_con_corrimiento = 0

    for idx, row in df.iterrows():
        if all(is_empty_value(row[col]) for col in columns):
            continue

        identificacion = limpiar_celda_tsv(row[id_col]) or "(Sin ID)"
        orden_val = limpiar_celda_tsv(row[orden_col]) if orden_col else ""
        fecha_val = limpiar_celda_tsv(row[fecha_col]) if fecha_col else ""
        tipo_examen_val = limpiar_celda_tsv(row[tipo_examen_col]) if tipo_examen_col else ""

        empty_core = [
            {
                "columna": col,
                "multilinea": any(k in normalize_name(col) for k in LONG_TEXT_KEYWORDS),
            }
            for col in core_cols
            if is_empty_value(row[col])
        ]

        # Clasificación clínica automática en memoria
        if clinical_cols:
            clinicas_llenas = sum(1 for col in clinical_cols if not is_empty_value(row[col]))
            estado_clinico = (
                "incompleta_sin_examenes" if clinicas_llenas == 0 else "completa_clinica"
            )
        else:
            estado_clinico = (
                "incompleta_sin_examenes"
                if len(empty_core) == len(core_cols) and len(core_cols) > 0
                else "completa_clinica"
            )

        motivos_corrimiento = _detectar_corrimiento_cabecera(
            row=row,
            id_col=id_col,
            tipo_examen_col=tipo_examen_col,
            nombre_cols=nombre_cols,
        )
        tiene_corrimiento = len(motivos_corrimiento) > 0

        fila_tsv = "\t".join(limpiar_celda_tsv(row[col]) for col in columns)

        if estado_clinico == "incompleta_sin_examenes":
            total_incompletas += 1
            faltantes_texto = (
                f"Sin exámenes/clínica ({len(empty_core)}/{len(core_cols)} CORE vacías)"
            )
            incompletas_tsv_rows.append(fila_tsv)
            claves_faltantes_rows.append(
                "\t".join(
                    [
                        limpiar_celda_tsv(orden_val),
                        limpiar_celda_tsv(fecha_val),
                        limpiar_celda_tsv(identificacion),
                        limpiar_celda_tsv(tipo_examen_val),
                        limpiar_celda_tsv(faltantes_texto),
                    ]
                )
            )
        else:
            total_completas += 1

        records.append(
            {
                "row_index": int(idx),
                "fila_excel": int(idx) + 2,
                "orden": orden_val,
                "fecha": fecha_val,
                "identificacion": identificacion,
                "tipo_examen": tipo_examen_val,
                "estado_clinico": estado_clinico,
                "core_vacias": empty_core,
                "total_core_vacias": len(empty_core),
                "total_core": len(core_cols),
                "fila_tsv": fila_tsv,
            }
        )

    return {
        "session_key": session_key,
        "filename": session.filename,
        "total_filas": total_filas,
        "total_columnas": len(columns),
        "identificaciones_unicas": identificaciones_unicas,
        "id_col": id_col,
        "core_columns": core_cols,
        "columnas_vacias": columnas_vacias,
        "total_columnas_vacias": len(columnas_vacias),
        "total_completas_clinica": total_completas,
        "total_incompletas_sin_examenes": total_incompletas,
        "tsv_incompletas_completo": "\n".join(incompletas_tsv_rows),
        "tsv_claves_faltantes": "\n".join(claves_faltantes_rows) if total_incompletas > 0 else "",
        "records": records,
    }


def extraer_empresas_de_sabana(df: pd.DataFrame) -> list[dict[str, Optional[str]]]:
    """Extrae pares únicos `(razon_social, nit)` desde la sábana en memoria (sin datos clínicos)."""
    columns = [str(c) for c in df.columns]
    empresa_col = _find_first_col(columns, EMPRESA_COLUMN_CANDIDATES)
    nit_col = _find_first_col(columns, NIT_COLUMN_CANDIDATES)
    if not empresa_col:
        return []

    vistas: dict[str, dict[str, Optional[str]]] = {}
    for _, row in df.iterrows():
        razon = limpiar_celda_tsv(row[empresa_col])
        if not razon:
            continue
        nit_val = limpiar_celda_tsv(row[nit_col]) if nit_col else ""
        key = normalize_name(razon)
        if key not in vistas:
            vistas[key] = {"razon_social": razon, "nit": nit_val or None}
        elif not vistas[key]["nit"] and nit_val:
            vistas[key]["nit"] = nit_val

    return list(vistas.values())


def analizar_xlsx(content: bytes, filename: str, user_id: int) -> dict[str, Any]:
    """Lee un archivo `.xlsx` o `.xlsm` en memoria (sin ejecutar macros) y retorna el análisis."""
    try:
        wb = openpyxl.load_workbook(
            io.BytesIO(content),
            data_only=True,
            read_only=True,
        )
        try:
            ws = wb.active
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if not header_row:
                raise ValueError("El archivo Excel no contiene encabezados procesables.")
            raw_headers = [
                str(c).strip() if c is not None and str(c).strip() else f"Col_{i + 1}"
                for i, c in enumerate(header_row)
            ]
            data_rows = [list(r) for r in rows_iter]
            df = pd.DataFrame(data_rows, columns=raw_headers, dtype=object)
        finally:
            wb.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            "No se pudo leer el archivo Excel (.xlsx / .xlsm). Verifica que sea un archivo válido."
        ) from exc

    if df.empty or len(df.columns) == 0:
        raise ValueError("El archivo .xlsx no contiene filas ni columnas procesables.")

    df.columns = [str(c).strip() for c in df.columns]
    columns = list(df.columns)
    id_col = find_id_column(columns)
    core_cols = detect_core_columns(columns, id_col)

    session_key = secrets.token_urlsafe(18)
    session = WorkbookSession(
        user_id=user_id,
        filename=filename,
        df=df,
        id_col=id_col,
        core_columns=core_cols,
        updated_at=time.time(),
    )
    with _STORE_LOCK:
        _cleanup_expired_locked()
        _WORKBOOK_STORE[session_key] = session

    payload = _build_summary_payload(session_key, session)
    payload["empresas_en_archivo"] = extraer_empresas_de_sabana(df)
    return payload


def completar_campos_core_vacios(
    session_key: str,
    user_id: int,
    row_index: int,
    valores: dict[str, str],
) -> tuple[dict[str, Any], int]:
    """Completa únicamente columnas CORE vacías sin sobrescribir datos ya existentes."""
    with _STORE_LOCK:
        _cleanup_expired_locked()
        session = _WORKBOOK_STORE.get(session_key)
        if session is None or session.user_id != user_id:
            raise KeyError("Sesión de sábana expirada o no encontrada. Vuelve a cargar el archivo.")

        if row_index not in session.df.index:
            raise IndexError("El índice de fila indicado no existe en la sábana.")

        allowed_core = set(session.core_columns)
        updated_count = 0
        for col, raw_val in valores.items():
            if col not in allowed_core:
                continue
            cleaned = str(raw_val).strip()
            if cleaned and is_empty_value(session.df.at[row_index, col]):
                session.df.at[row_index, col] = cleaned
                updated_count += 1

        session.updated_at = time.time()
        payload = _build_summary_payload(session_key, session)
        return payload, updated_count


def get_session_columns(session_key: Optional[str], user_id: int) -> Optional[list[str]]:
    """Retorna los encabezados exactos de la sábana cargada en memoria para el usuario."""
    if not session_key:
        return None
    with _STORE_LOCK:
        _cleanup_expired_locked()
        session = _WORKBOOK_STORE.get(session_key)
        if session is None or session.user_id != user_id:
            return None
        return [str(c) for c in session.df.columns]


def exportar_xlsx(session_key: str, user_id: int) -> tuple[bytes, str]:
    """Serializa la sábana actualizada en memoria como `.xlsx`."""
    with _STORE_LOCK:
        _cleanup_expired_locked()
        session = _WORKBOOK_STORE.get(session_key)
        if session is None or session.user_id != user_id:
            raise KeyError("Sesión de sábana expirada o no encontrada.")

        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            session.df.to_excel(writer, index=False)
        buffer.seek(0)
        base_name = re.sub(r"\.xlsm$", ".xlsx", session.filename, flags=re.IGNORECASE)
        return buffer.getvalue(), f"actualizado_{base_name}"
