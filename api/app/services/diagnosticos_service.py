"""Lógica de dominio para Diagnósticos de Condiciones de Salud (sábana EMO / DCS-INF-01).

Procesa archivos `.xlsx` exclusivamente en memoria para cumplir con Habeas Data
y Resolución 1995 de 1999 (sin persistir historias clínicas ni sábanas en disco).
"""

from __future__ import annotations

import io
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional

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

ID_COLUMN_CANDIDATES: tuple[str, ...] = (
    "identificacion",
    "numero_identificacion",
    "nro_identificacion",
    "documento",
    "numero_documento",
    "cedula",
)

LONG_TEXT_KEYWORDS: tuple[str, ...] = (
    "diagnostico",
    "recomendacion",
    "restriccion",
    "observacion",
    "antecedente",
    "concepto",
)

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


def is_empty_value(value: Any) -> bool:
    """Determina si una celda está vacía."""
    if value is None or pd.isna(value):
        return True
    return str(value).strip() == ""


def find_id_column(columns: list[str]) -> str:
    """Identifica la columna de `Identificacion` en la sábana."""
    for col in columns:
        if col == "Identificacion":
            return col
    normalized_map = {normalize_name(col): col for col in columns}
    for candidate in ID_COLUMN_CANDIDATES:
        if candidate in normalized_map:
            return normalized_map[candidate]
    return columns[0]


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

    total_filas = int(len(df))
    ids_series = df[id_col].dropna().map(lambda v: str(v).strip())
    identificaciones_unicas = int(ids_series[ids_series != ""].nunique())
    columnas_vacias = [col for col in columns if df[col].map(is_empty_value).all()]

    records: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        raw_id = row[id_col]
        identificacion = "" if is_empty_value(raw_id) else str(raw_id).strip()
        if not identificacion:
            continue
        empty_core = [
            {
                "columna": col,
                "multilinea": any(k in normalize_name(col) for k in LONG_TEXT_KEYWORDS),
            }
            for col in core_cols
            if is_empty_value(row[col])
        ]
        records.append(
            {
                "row_index": int(idx),
                "fila_excel": int(idx) + 2,
                "identificacion": identificacion,
                "core_vacias": empty_core,
                "total_core_vacias": len(empty_core),
                "total_core": len(core_cols),
            }
        )

    return {
        "session_key": session_key,
        "filename": session.filename,
        "total_filas": total_filas,
        "identificaciones_unicas": identificaciones_unicas,
        "id_col": id_col,
        "core_columns": core_cols,
        "columnas_vacias": columnas_vacias,
        "total_columnas_vacias": len(columnas_vacias),
        "records": records,
    }


def analizar_xlsx(content: bytes, filename: str, user_id: int) -> dict[str, Any]:
    """Lee un archivo `.xlsx` en memoria, almacena la sesión temporal y retorna el análisis."""
    try:
        df = pd.read_excel(io.BytesIO(content), dtype=object)
    except Exception as exc:
        raise ValueError("No se pudo leer el archivo .xlsx. Verifica que sea un Excel válido.") from exc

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

    return _build_summary_payload(session_key, session)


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
        return buffer.getvalue(), f"actualizado_{session.filename}"
