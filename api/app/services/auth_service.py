"""Servicio de autenticación y sesiones firmadas."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Optional

from werkzeug.security import check_password_hash

from app.config import settings
from app.db import get_connection, get_default_opcion_id, registrar_auditoria


def verify_password(pwhash: str, password: str) -> bool:
    """Valida `password` contra `usuarios.password_hash` con Werkzeug."""
    if not pwhash or not password:
        return False
    try:
        return check_password_hash(pwhash, password)
    except (ValueError, TypeError):
        return False


def create_session_token(user_id: int, nombre: str) -> str:
    """Genera un token firmado HMAC-SHA256 con expiración."""
    payload = {
        "uid": user_id,
        "name": nombre,
        "exp": int(time.time()) + settings.session_max_age,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(
        settings.session_secret.encode("utf-8"),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: Optional[str]) -> Optional[dict[str, Any]]:
    """Valida firma y expiración del token de sesión."""
    if not token or "." not in token:
        return None
    b64, provided_sig = token.rsplit(".", 1)
    expected_sig = hmac.new(
        settings.session_secret.encode("utf-8"),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    uid = payload.get("uid")
    name = payload.get("name")
    if not isinstance(uid, int) or not isinstance(name, str):
        return None
    return {"id": uid, "nombre": name}


def authenticate_user(nombre: str, password: str) -> Optional[dict[str, Any]]:
    """Autentica un usuario activo en PostgreSQL y registra auditoría en `usuarios`."""
    nombre_limpio = nombre.strip()
    if not nombre_limpio or not password:
        return None

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nombre, password_hash
                FROM usuarios
                WHERE nombre = %s AND activo = TRUE
                LIMIT 1
                """,
                (nombre_limpio,),
            )
            row = cur.fetchone()

        if row is None:
            return None

        usuario_id, usuario_nombre, password_hash = int(row[0]), row[1], row[2]
        if not verify_password(password_hash, password):
            return None

        opcion_id = get_default_opcion_id(conn)
        if opcion_id is not None:
            registrar_auditoria(
                conn=conn,
                usuario_id=usuario_id,
                empresa_id=None,
                opcion_id=opcion_id,
                tabla_afectada="usuarios",
            )
            conn.commit()

        return {"id": usuario_id, "nombre": usuario_nombre}


def get_active_user_by_id(usuario_id: int) -> Optional[dict[str, Any]]:
    """Confirma que el usuario de la sesión siga activo en PostgreSQL."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nombre
                FROM usuarios
                WHERE id = %s AND activo = TRUE
                LIMIT 1
                """,
                (usuario_id,),
            )
            row = cur.fetchone()
    if row is None:
        return None
    return {"id": int(row[0]), "nombre": row[1]}
