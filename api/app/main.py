"""Aplicación FastAPI principal para sst-protegerips."""

from __future__ import annotations

import io
import logging
from typing import Any, Optional

import psycopg
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.db import get_connection, get_default_opcion_id, registrar_auditoria
from app.schemas import (
    AuditoriaOut,
    AuthResponse,
    DiagnosticoCompletarRequest,
    EmpresaCreateRequest,
    EmpresaOut,
    LoginRequest,
    OpcionOut,
    UserOut,
)
from app.services.auth_service import (
    authenticate_user,
    create_session_token,
    get_active_user_by_id,
    verify_session_token,
)
from app.services.diagnosticos_service import (
    analizar_xlsx,
    completar_campos_core_vacios,
    exportar_xlsx,
)
from app.services.profesiogramas_service import obtener_estado_profesiogramas

logger = logging.getLogger("sst_protegerips.api")

app = FastAPI(
    title="sst-protegerips API",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Manejo global de errores (siempre JSON limpio, nunca tracebacks ni SQL crudo)
# ---------------------------------------------------------------------------


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Solicitud inválida."
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [
        ".".join(str(part) for part in err.get("loc", []) if part != "body")
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "Los datos enviados no son válidos.",
            "campos": [f for f in fields if f],
        },
    )


@app.exception_handler(psycopg.Error)
async def psycopg_exception_handler(_request: Request, exc: psycopg.Error) -> JSONResponse:
    logger.exception("Error de base de datos PostgreSQL: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"error": "No fue posible completar la operación en la base de datos."},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error interno no controlado: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Ocurrió un error interno. Intenta nuevamente."},
    )


# ---------------------------------------------------------------------------
# Dependencia de sesión autenticada
# ---------------------------------------------------------------------------


def get_current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(settings.session_cookie_name)
    session_data = verify_session_token(token)
    if session_data is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión no iniciada o expirada.",
        )

    user = get_active_user_by_id(session_data["id"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El usuario ya no se encuentra activo.",
        )
    return user


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Autenticación
# ---------------------------------------------------------------------------


@app.post("/api/auth/login", response_model=AuthResponse)
def auth_login(payload: LoginRequest, response: Response) -> AuthResponse:
    user = authenticate_user(payload.nombre, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas o usuario inactivo.",
        )

    token = create_session_token(user["id"], user["nombre"])
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=settings.session_max_age,
        path="/",
    )
    return AuthResponse(user=UserOut(**user))


@app.post("/api/auth/logout")
def auth_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return {"ok": True}


@app.get("/api/auth/me", response_model=AuthResponse)
def auth_me(current_user: dict[str, Any] = Depends(get_current_user)) -> AuthResponse:
    return AuthResponse(user=UserOut(**current_user))


# ---------------------------------------------------------------------------
# Opciones, Empresas y Auditoría
# ---------------------------------------------------------------------------


@app.get("/api/opciones")
def list_opciones(_current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, list[OpcionOut]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, nombre, ruta_archivo, activa
                FROM opciones
                WHERE activa = TRUE
                ORDER BY id ASC
                """
            )
            rows = cur.fetchall()

    items = [
        OpcionOut(id=int(r[0]), nombre=r[1], ruta_archivo=r[2], activa=bool(r[3]))
        for r in rows
    ]
    return {"items": items}


@app.get("/api/empresas")
def list_empresas(
    nit: Optional[str] = Query(default=None, max_length=32),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, list[EmpresaOut]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            if nit and nit.strip():
                search = nit.strip()
                cur.execute(
                    """
                    SELECT id, nit, razon_social, creado_en
                    FROM empresas
                    WHERE nit ILIKE %s OR razon_social ILIKE %s
                    ORDER BY razon_social ASC
                    """,
                    (f"%{search}%", f"%{search}%"),
                )
            else:
                cur.execute(
                    """
                    SELECT id, nit, razon_social, creado_en
                    FROM empresas
                    ORDER BY creado_en DESC, id DESC
                    """
                )
            rows = cur.fetchall()

        if nit and nit.strip() and len(rows) == 1:
            opcion_id = get_default_opcion_id(conn)
            if opcion_id is not None:
                registrar_auditoria(
                    conn=conn,
                    usuario_id=current_user["id"],
                    empresa_id=int(rows[0][0]),
                    opcion_id=opcion_id,
                    tabla_afectada="empresas",
                )
                conn.commit()

    items = [
        EmpresaOut(id=int(r[0]), nit=r[1], razon_social=r[2], creado_en=r[3])
        for r in rows
    ]
    return {"items": items}


@app.post("/api/empresas", status_code=status.HTTP_201_CREATED)
def create_empresa(
    payload: EmpresaCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, EmpresaOut]:
    nit_clean = payload.nit.strip()
    razon_clean = payload.razon_social.strip()
    if not nit_clean or not razon_clean:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El NIT y la razón social son obligatorios.",
        )

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO empresas (nit, razon_social)
                    VALUES (%s, %s)
                    RETURNING id, nit, razon_social, creado_en
                    """,
                    (nit_clean, razon_clean),
                )
                row = cur.fetchone()

            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="No se pudo registrar la empresa.",
                )

            opcion_id = get_default_opcion_id(conn)
            if opcion_id is not None:
                registrar_auditoria(
                    conn=conn,
                    usuario_id=current_user["id"],
                    empresa_id=int(row[0]),
                    opcion_id=opcion_id,
                    tabla_afectada="empresas",
                )
            conn.commit()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una empresa registrada con el NIT {nit_clean}.",
        )

    return {
        "empresa": EmpresaOut(
            id=int(row[0]),
            nit=row[1],
            razon_social=row[2],
            creado_en=row[3],
        )
    }


@app.get("/api/auditoria")
def list_auditoria(
    tabla: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
    _current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, list[AuditoriaOut]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            if tabla and tabla.strip():
                cur.execute(
                    """
                    SELECT
                        a.id,
                        a.usuario_id,
                        u.nombre,
                        a.empresa_id,
                        e.nit,
                        e.razon_social,
                        a.opcion_id,
                        o.nombre,
                        a.tabla_afectada
                    FROM auditoria a
                    LEFT JOIN usuarios u ON u.id = a.usuario_id
                    LEFT JOIN empresas e ON e.id = a.empresa_id
                    LEFT JOIN opciones o ON o.id = a.opcion_id
                    WHERE a.tabla_afectada = %s
                    ORDER BY a.id DESC
                    LIMIT %s
                    """,
                    (tabla.strip(), limit),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        a.id,
                        a.usuario_id,
                        u.nombre,
                        a.empresa_id,
                        e.nit,
                        e.razon_social,
                        a.opcion_id,
                        o.nombre,
                        a.tabla_afectada
                    FROM auditoria a
                    LEFT JOIN usuarios u ON u.id = a.usuario_id
                    LEFT JOIN empresas e ON e.id = a.empresa_id
                    LEFT JOIN opciones o ON o.id = a.opcion_id
                    ORDER BY a.id DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
            rows = cur.fetchall()

    items = [
        AuditoriaOut(
            id=int(r[0]),
            usuario_id=int(r[1]),
            usuario_nombre=r[2],
            empresa_id=int(r[3]) if r[3] is not None else None,
            empresa_nit=r[4],
            empresa_razon_social=r[5],
            opcion_id=int(r[6]),
            opcion_nombre=r[7],
            tabla_afectada=r[8],
        )
        for r in rows
    ]
    return {"items": items}


# ---------------------------------------------------------------------------
# Diagnósticos de Condiciones de Salud y Profesiogramas
# ---------------------------------------------------------------------------


@app.post("/api/diagnosticos/analizar")
async def diagnosticos_analizar(
    file: UploadFile = File(...),
    empresa_id: Optional[int] = Form(default=None),
    opcion_id: Optional[int] = Form(default=None),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    filename = file.filename or "sabana.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se permiten archivos en formato .xlsx.",
        )

    content = await file.read()
    try:
        result = analizar_xlsx(content=content, filename=filename, user_id=current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    with get_connection() as conn:
        audit_opcion_id = opcion_id if opcion_id is not None else get_default_opcion_id(conn)
        if audit_opcion_id is not None:
            registrar_auditoria(
                conn=conn,
                usuario_id=current_user["id"],
                empresa_id=empresa_id,
                opcion_id=audit_opcion_id,
                tabla_afectada="opciones",
            )
            conn.commit()

    return result


@app.post("/api/diagnosticos/completar")
def diagnosticos_completar(
    payload: DiagnosticoCompletarRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        summary, updated_count = completar_campos_core_vacios(
            session_key=payload.session_key,
            user_id=current_user["id"],
            row_index=payload.row_index,
            valores=payload.valores,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc.args[0]))
    except IndexError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if updated_count > 0:
        with get_connection() as conn:
            audit_opcion_id = (
                payload.opcion_id if payload.opcion_id is not None else get_default_opcion_id(conn)
            )
            if audit_opcion_id is not None:
                registrar_auditoria(
                    conn=conn,
                    usuario_id=current_user["id"],
                    empresa_id=payload.empresa_id,
                    opcion_id=audit_opcion_id,
                    tabla_afectada="opciones",
                )
                conn.commit()

    return {"updated_count": updated_count, **summary}


@app.get("/api/diagnosticos/descargar/{session_key}")
def diagnosticos_descargar(
    session_key: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    try:
        content, filename = exportar_xlsx(session_key=session_key, user_id=current_user["id"])
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc.args[0]))

    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/profesiogramas/estado")
def profesiogramas_estado(
    _current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return obtener_estado_profesiogramas()
