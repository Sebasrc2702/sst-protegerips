"""Esquemas Pydantic de entrada y salida de la API."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=256)


class UserOut(BaseModel):
    id: int
    nombre: str


class AuthResponse(BaseModel):
    user: UserOut


class OpcionOut(BaseModel):
    id: int
    nombre: str
    ruta_archivo: str
    activa: bool


class EmpresaCreateRequest(BaseModel):
    nit: Optional[str] = Field(default=None, max_length=32)
    razon_social: str = Field(..., min_length=2, max_length=255)


class EmpresaUpdateNitRequest(BaseModel):
    nit: str = Field(..., min_length=3, max_length=32)


class EmpresaOut(BaseModel):
    id: int
    nit: Optional[str] = None
    razon_social: str
    creado_en: datetime


class AuditoriaOut(BaseModel):
    id: int
    usuario_id: int
    usuario_nombre: Optional[str] = None
    empresa_id: Optional[int] = None
    empresa_nit: Optional[str] = None
    empresa_razon_social: Optional[str] = None
    opcion_id: int
    opcion_nombre: Optional[str] = None
    tabla_afectada: str


class DiagnosticoCompletarRequest(BaseModel):
    session_key: str = Field(..., min_length=8, max_length=64)
    row_index: int = Field(..., ge=0)
    valores: dict[str, str]
    empresa_id: Optional[int] = None
    opcion_id: Optional[int] = None
