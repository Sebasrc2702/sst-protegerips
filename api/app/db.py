"""Conexión PostgreSQL y utilidades de auditoría para la API."""

from __future__ import annotations

from typing import Optional

import psycopg

from app.config import settings


def get_connection() -> psycopg.Connection:
    """Abre una conexión a PostgreSQL con las credenciales configuradas."""
    return psycopg.connect(
        host=settings.pg_host,
        port=settings.pg_port,
        dbname=settings.pg_database,
        user=settings.pg_user,
        password=settings.pg_password,
    )


def get_default_opcion_id(conn: psycopg.Connection) -> Optional[int]:
    """Retorna el id de la primera opción activa (o primera disponible)."""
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
    """Inserta un registro en `auditoria` dentro de la transacción activa."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO auditoria (usuario_id, empresa_id, opcion_id, tabla_afectada)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (usuario_id, empresa_id, opcion_id, tabla_afectada),
        )
        row = cur.fetchone()
        if row is None:
            raise RuntimeError("No se pudo registrar el evento de auditoría.")
        return int(row[0])
