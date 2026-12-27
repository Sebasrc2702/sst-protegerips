"""Lógica de dominio para el módulo de Profesiogramas."""

from __future__ import annotations

from typing import Any


def obtener_estado_profesiogramas() -> dict[str, Any]:
    """Retorna el estado actual y alcance planificado del módulo de Profesiogramas."""
    return {
        "modulo": "Profesiogramas",
        "estado": "en_construccion",
        "mensaje": "Módulo en construcción",
        "alcance": [
            "Definición de perfiles médicos ocupacionales por cargo y exposición a peligros.",
            "Asignación de exámenes periódicos, de ingreso, egreso y paraclínicos requeridos.",
            "Trazabilidad normativa alineada a Decreto 1072/2015, Res. 0312/2019 y Res. 1843/2025.",
        ],
    }
