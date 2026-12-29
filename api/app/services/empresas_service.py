"""Servicio de gestión y auto-registro de `empresas` sin duplicados."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

import psycopg

from app.db import get_connection, get_default_opcion_id, registrar_auditoria


def _normalize_company_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.strip().lower())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip()


def _normalize_nit(nit: Optional[str]) -> Optional[str]:
    if not nit:
        return None
    cleaned = re.sub(r"\s+", "", str(nit).strip())
    return cleaned or None


def sincronizar_empresas_desde_sabana(
    conn: psycopg.Connection,
    empresas_archivo: list[dict[str, Optional[str]]],
    usuario_id: int,
    opcion_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Inserta empresas nuevas detectadas en la sábana sin duplicar por NIT o nombre normalizado.

    Si una empresa existente tenía `nit IS NULL` y el archivo trae su NIT (y no está
    en uso por otra empresa), lo completa automáticamente.
    Retorna la lista de empresas resueltas (existentes o recién creadas).
    """
    if not empresas_archivo:
        return []

    audit_opcion_id = opcion_id if opcion_id is not None else get_default_opcion_id(conn)

    with conn.cursor() as cur:
        cur.execute("SELECT id, nit, razon_social, creado_en FROM empresas ORDER BY id ASC")
        existing_rows = cur.fetchall()

    by_nit: dict[str, dict[str, Any]] = {}
    by_norm_name: dict[str, dict[str, Any]] = {}
    for row in existing_rows:
        item = {
            "id": int(row[0]),
            "nit": row[1],
            "razon_social": row[2],
            "creado_en": row[3],
        }
        if item["nit"]:
            by_nit[_normalize_nit(item["nit"]) or ""] = item
        by_norm_name[_normalize_company_name(item["razon_social"])] = item

    resueltas: list[dict[str, Any]] = []
    vistas_ids: set[int] = set()

    for entry in empresas_archivo:
        razon_raw = (entry.get("razon_social") or "").strip()
        if not razon_raw:
            continue
        nit_clean = _normalize_nit(entry.get("nit"))
        norm_name = _normalize_company_name(razon_raw)

        matched = (by_nit.get(nit_clean) if nit_clean else None) or by_norm_name.get(norm_name)

        if matched is not None:
            if not matched["nit"] and nit_clean and nit_clean not in by_nit:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE empresas
                        SET nit = %s
                        WHERE id = %s
                        RETURNING id, nit, razon_social, creado_en
                        """,
                        (nit_clean, matched["id"]),
                    )
                    updated = cur.fetchone()
                if updated:
                    matched = {
                        "id": int(updated[0]),
                        "nit": updated[1],
                        "razon_social": updated[2],
                        "creado_en": updated[3],
                    }
                    by_nit[nit_clean] = matched
                    by_norm_name[norm_name] = matched
                    if audit_opcion_id is not None:
                        registrar_auditoria(
                            conn=conn,
                            usuario_id=usuario_id,
                            empresa_id=matched["id"],
                            opcion_id=audit_opcion_id,
                            tabla_afectada="empresas",
                        )

            if matched["id"] not in vistas_ids:
                vistas_ids.add(matched["id"])
                resueltas.append(matched)
            continue

        # Insertar nueva empresa (con `nit = NULL` si el archivo no lo trajo)
        nit_to_insert = nit_clean if (nit_clean and nit_clean not in by_nit) else None
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO empresas (nit, razon_social)
                VALUES (%s, %s)
                RETURNING id, nit, razon_social, creado_en
                """,
                (nit_to_insert, razon_raw),
            )
            inserted = cur.fetchone()

        if inserted is None:
            continue

        nueva = {
            "id": int(inserted[0]),
            "nit": inserted[1],
            "razon_social": inserted[2],
            "creado_en": inserted[3],
        }
        if nueva["nit"]:
            by_nit[_normalize_nit(nueva["nit"]) or ""] = nueva
        by_norm_name[norm_name] = nueva

        if audit_opcion_id is not None:
            registrar_auditoria(
                conn=conn,
                usuario_id=usuario_id,
                empresa_id=nueva["id"],
                opcion_id=audit_opcion_id,
                tabla_afectada="empresas",
            )

        if nueva["id"] not in vistas_ids:
            vistas_ids.add(nueva["id"])
            resueltas.append(nueva)

    return resueltas


def actualizar_nit_empresa(
    empresa_id: int,
    nit: str,
    usuario_id: int,
) -> Optional[dict[str, Any]]:
    """Actualiza el NIT de una empresa existente y registra trazabilidad en `auditoria`."""
    nit_clean = _normalize_nit(nit)
    if not nit_clean:
        raise ValueError("El NIT no puede estar vacío.")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE empresas
                SET nit = %s
                WHERE id = %s
                RETURNING id, nit, razon_social, creado_en
                """,
                (nit_clean, empresa_id),
            )
            row = cur.fetchone()

        if row is None:
            return None

        opcion_id = get_default_opcion_id(conn)
        if opcion_id is not None:
            registrar_auditoria(
                conn=conn,
                usuario_id=usuario_id,
                empresa_id=int(row[0]),
                opcion_id=opcion_id,
                tabla_afectada="empresas",
            )
        conn.commit()

    return {
        "id": int(row[0]),
        "nit": row[1],
        "razon_social": row[2],
        "creado_en": row[3],
    }
