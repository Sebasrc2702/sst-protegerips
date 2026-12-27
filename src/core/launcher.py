"""Lanzador y operaciones de negocio sobre `empresas` y `opciones` con auditoría."""

from __future__ import annotations

import getpass
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.auth.auth import login
from src.core.db import get_connection, get_default_opcion_id, registrar_auditoria


def buscar_empresa_por_nit(
    nit: str,
    usuario_id: Optional[int] = None,
    opcion_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Busca una empresa por `nit` exacto. Si existe y se pasa `usuario_id`, audita en `empresas`."""
    nit_limpio = nit.strip()
    if not nit_limpio:
        return None

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nit, razon_social, creado_en
                FROM empresas
                WHERE nit = %s
                LIMIT 1
                """,
                (nit_limpio,),
            )
            row = cur.fetchone()

        if row is None:
            return None

        empresa = {
            "id": int(row[0]),
            "nit": row[1],
            "razon_social": row[2],
            "creado_en": row[3],
        }

        if usuario_id is not None:
            audit_opcion_id = opcion_id if opcion_id is not None else get_default_opcion_id(conn)
            if audit_opcion_id is not None:
                registrar_auditoria(
                    conn=conn,
                    usuario_id=usuario_id,
                    empresa_id=empresa["id"],
                    opcion_id=audit_opcion_id,
                    tabla_afectada="empresas",
                )
                conn.commit()

        return empresa


def registrar_empresa(
    nit: str,
    razon_social: str,
    usuario_id: Optional[int] = None,
    opcion_id: Optional[int] = None,
) -> dict[str, Any]:
    """Inserta una nueva empresa en `empresas` y registra auditoría en `empresas`."""
    nit_limpio = nit.strip()
    razon_limpia = razon_social.strip()
    if not nit_limpio or not razon_limpia:
        raise ValueError("El NIT y la razón social son obligatorios.")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO empresas (nit, razon_social)
                VALUES (%s, %s)
                RETURNING id, nit, razon_social, creado_en
                """,
                (nit_limpio, razon_limpia),
            )
            row = cur.fetchone()

        if row is None:
            raise RuntimeError("No se pudo registrar la empresa.")

        empresa = {
            "id": int(row[0]),
            "nit": row[1],
            "razon_social": row[2],
            "creado_en": row[3],
        }

        if usuario_id is not None:
            audit_opcion_id = opcion_id if opcion_id is not None else get_default_opcion_id(conn)
            if audit_opcion_id is not None:
                registrar_auditoria(
                    conn=conn,
                    usuario_id=usuario_id,
                    empresa_id=empresa["id"],
                    opcion_id=audit_opcion_id,
                    tabla_afectada="empresas",
                )

        conn.commit()
        return empresa


def buscar_o_registrar_empresa(
    nit: str,
    razon_social: Optional[str],
    usuario_id: int,
    opcion_id: Optional[int] = None,
) -> tuple[dict[str, Any], bool]:
    """Busca una empresa por `nit`; si no existe, la registra usando `razon_social`.

    Audita siempre en `auditoria` (`tabla_afectada = 'empresas'`).
    Retorna `(empresa, fue_creada)`.
    """
    existente = buscar_empresa_por_nit(nit, usuario_id=usuario_id, opcion_id=opcion_id)
    if existente is not None:
        return existente, False

    if not razon_social or not razon_social.strip():
        raise ValueError(f"No existe empresa con NIT '{nit}' y no se suministró razón social.")

    nueva = registrar_empresa(
        nit=nit,
        razon_social=razon_social,
        usuario_id=usuario_id,
        opcion_id=opcion_id,
    )
    return nueva, True


def listar_opciones_activas() -> list[dict[str, Any]]:
    """Lista todas las opciones con `activa = TRUE` ordenadas por `id`."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nombre, ruta_archivo
                FROM opciones
                WHERE activa = TRUE
                ORDER BY id ASC
                """
            )
            rows = cur.fetchall()

    return [
        {"id": int(r[0]), "nombre": r[1], "ruta_archivo": r[2]}
        for r in rows
    ]


def auditar_opcion(
    usuario_id: int,
    empresa_id: Optional[int],
    opcion_id: int,
) -> int:
    """Registra en `auditoria` el uso de una opción (`tabla_afectada = 'opciones'`)."""
    with get_connection() as conn:
        audit_id = registrar_auditoria(
            conn=conn,
            usuario_id=usuario_id,
            empresa_id=empresa_id,
            opcion_id=opcion_id,
            tabla_afectada="opciones",
        )
        conn.commit()
        return audit_id


def ejecutar_opcion(
    opcion: dict[str, Any],
    usuario_id: int,
    empresa_id: Optional[int] = None,
    args: Optional[list[str]] = None,
) -> subprocess.CompletedProcess:
    """Audita en `opciones` y ejecuta el script indicado en `opcion['ruta_archivo']`."""
    script_path = (ROOT_DIR / opcion["ruta_archivo"]).resolve()
    try:
        script_path.relative_to(ROOT_DIR)
    except ValueError as exc:
        raise ValueError(f"Ruta fuera del repositorio: {opcion['ruta_archivo']}") from exc

    if not script_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de la opción: {script_path}")

    auditar_opcion(
        usuario_id=usuario_id,
        empresa_id=empresa_id,
        opcion_id=int(opcion["id"]),
    )

    cmd = [sys.executable, str(script_path), *(args or [])]
    return subprocess.run(cmd, cwd=str(ROOT_DIR), check=False)


def main() -> None:
    """Flujo interactivo de consola: login -> empresa por NIT -> menú de opciones."""
    print("=== sst-protegerips ===")
    nombre = input("Usuario: ").strip()
    password = getpass.getpass("Contraseña: ")

    usuario = login(nombre, password)
    if usuario is None:
        print("Credenciales inválidas o usuario inactivo.")
        sys.exit(1)

    print(f"Bienvenido, {usuario['nombre']}.")
    nit = input("NIT de la empresa: ").strip()
    empresa = buscar_empresa_por_nit(nit, usuario_id=usuario["id"])
    if empresa is None:
        print(f"No existe empresa registrada con NIT {nit}.")
        razon_social = input("Razón social para registrar nueva empresa: ").strip()
        empresa = registrar_empresa(nit, razon_social, usuario_id=usuario["id"])
        print(f"Empresa registrada: {empresa['razon_social']} ({empresa['nit']}).")
    else:
        print(f"Empresa seleccionada: {empresa['razon_social']} ({empresa['nit']}).")

    opciones = listar_opciones_activas()
    if not opciones:
        print("No hay opciones activas configuradas.")
        return

    print("\nOpciones disponibles:")
    for idx, op in enumerate(opciones, start=1):
        print(f"  {idx}. {op['nombre']} ({op['ruta_archivo']})")

    eleccion = input("\nSelecciona el número de opción: ").strip()
    if not eleccion.isdigit() or not (1 <= int(eleccion) <= len(opciones)):
        print("Selección inválida.")
        sys.exit(1)

    opcion = opciones[int(eleccion) - 1]
    ejecutar_opcion(opcion, usuario_id=usuario["id"], empresa_id=empresa["id"])


if __name__ == "__main__":
    main()
