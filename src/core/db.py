"""Conexión a PostgreSQL y utilidades de auditoría para sst-protegerips."""

from __future__ import annotations

import os
from typing import Optional

import psycopg

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


def get_connection() -> psycopg.Connection:
    """Abre y retorna una conexión a PostgreSQL.

    Prioriza variables de entorno ya definidas (por ejemplo en Docker Compose:
    `PGHOST=db`, `PGPORT=5432`) y usa `.env` como respaldo para ejecución local
    (`PGHOST=localhost`, `PGPORT=5433`).
    """
    if load_dotenv is not None:
        load_dotenv(override=False)

    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg.connect(database_url)

    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5433"),
        dbname=os.getenv("PGDATABASE", "sst_protegerips"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", ""),
    )


def get_default_opcion_id(conn: psycopg.Connection) -> Optional[int]:
    """Retorna el `id` de la primera opción activa (o primera disponible) para auditoría."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM opciones
            ORDER BY activa DESC, id ASC
            LIMIT 1
            """
        )
        row = cur.fetchone()
        return int(row[0]) if row else None


def registrar_auditoria(
    conn: psycopg.Connection,
    usuario_id: int,
    empresa_id: Optional[int],
    opcion_id: int,
    tabla_afectada: str,
) -> int:
    """Registra un evento en la tabla `auditoria` dentro de la transacción actual.

    Retorna el `id` generado del registro de auditoría.
    """
    sql = """
        INSERT INTO auditoria (usuario_id, empresa_id, opcion_id, tabla_afectada)
        VALUES (%s, %s, %s, %s)
        RETURNING id
    """
    with conn.cursor() as cur:
        cur.execute(sql, (usuario_id, empresa_id, opcion_id, tabla_afectada))
        row = cur.fetchone()
        if row is None:
            raise RuntimeError("No se pudo obtener el id del registro de auditoría.")
        return int(row[0])
