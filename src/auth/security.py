"""Utilidades de hash y verificación de contraseñas para sst-protegerips."""

from __future__ import annotations

import hashlib
import hmac
import secrets


def hash_password(plain_password: str, iterations: int = 200_000) -> str:
    """Genera un hash PBKDF2-HMAC-SHA256 con sal aleatoria."""
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${derived}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verifica la contraseña contra `usuarios.password_hash`.

    Soporta:
    - Formato `pbkdf2_sha256$<iteraciones>$<salt>$<hex>`.
    - Hash SHA-256 hexadecimal (64 caracteres).
    - Comparación directa en tiempo constante (útil para entornos locales de prueba).
    """
    if not stored_hash:
        return False

    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$")
        if len(parts) != 4:
            return False
        _, iter_str, salt, expected_hex = parts
        try:
            iterations = int(iter_str)
        except ValueError:
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return hmac.compare_digest(derived, expected_hex)

    if len(stored_hash) == 64:
        try:
            int(stored_hash, 16)
        except ValueError:
            pass
        else:
            sha256_hex = hashlib.sha256(plain_password.encode("utf-8")).hexdigest()
            if hmac.compare_digest(sha256_hex, stored_hash.lower()):
                return True

    return hmac.compare_digest(plain_password, stored_hash)
