"""Extractor de historias clínicas ocupacionales (PDF) en dos capas para sábana TSV de 157 columnas.

- Capa 1 (`capa_1_simedi`): extractor estructurado para plantilla SIMEDI.
- Capa 2 (`capa_2_generico`): extractor genérico por sinónimos y patrones clínicos
  (sin API keys ni LLM local).
- Normalización estricta a catálogo corto de la sábana real (`DCS-INF-01`).
- OCR liviano únicamente sobre el recorte superior de la página 1 cuando `Sexo`
  no aparece en texto plano.

Cumplimiento Habeas Data / Res. 1995 de 1999:
Todo procesamiento ocurre exclusivamente en memoria; no se almacenan PDFs ni
datos clínicos crudos en disco ni en base de datos.
"""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Optional, Union

import pdfplumber

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

TOTAL_COLUMNAS_SABANA = 157

# Mapeo exacto (0-based) al esquema de 157 columnas de la sábana (col A = 0 .. col FA = 156).
SABANA_FIELD_INDEX_MAP: dict[str, int] = {
    "Orden": 0,                      # A
    "Fecha": 1,                      # B
    "Identificacion": 2,             # C
    "Primer_Apellido": 3,            # D
    "Segundo_Apellido": 4,           # E
    "Primer_Nombre": 5,              # F
    "Segundo_Nombre": 6,             # G
    "Sexo": 7,                       # H
    "Estado_Civil": 8,               # I
    "Escolaridad": 9,                # J
    "Lateralidad": 10,               # K
    "Fecha_Nacimiento": 11,          # L
    "Edad": 12,                      # M
    "Cargo": 14,                     # O
    "Tipo_Examen": 15,               # P
    "Examenes_Practicados": 21,      # V
    "Visiometria": 22,               # W
    "Optometria": 23,                # X
    "Audiometria": 24,               # Y
    "Espirometria": 25,              # Z
    "Electro": 26,                   # AA
    "A_Osteomuscular": 27,           # AB
    "A_Alturas": 28,                 # AC
    "A_Cardiovascular": 29,          # AD
    "C_Medico_Ocupacional": 30,      # AE
    "Peso_Kg": 41,                   # AP
    "Talla_M": 42,                   # AQ (Talla en metros, ej. 1.73)
    "IMC": 43,                       # AR
    "Clasificacion_IMC": 44,         # AS (Interpretacion)
    "Actividad_Fisica": 45,          # AT (Si / No)
    "Alcohol": 46,                   # AU
    "Fuma": 47,                      # AV (Cigarrillo)
    "Accidentes_Trabajo": 48,        # AW (Si / No)
    "Enfermedades": 49,              # AX (Si / No)
    "Osteomuscular": 107,            # DD (Caso Descartado por defecto)
    "Diagnostico_Principal": 111,    # DH (Diagnostico 1(medico))
    "Concepto_Aptitud": 128,         # DY (Resultados catálogo corto)
    "Recomendaciones": 129,          # DZ
    "Tension_Arterial": 131,         # EB (Tension)
    "Frec_Cardiaca": 133,            # ED (Frec. Cardiaca)
    "Empresa": 135,                  # EF
    "Fecha_Examen": 138,             # EI (Fecha examen YYYY-MM-DD)
    "Lugar_Nacimiento": 139,         # EJ (Lugar nacimiento)
    "CIE10_Principal": 150,          # EU (CIE10)
    "Estrato": 153,                  # EX (Estrato catálogo)
}

_DEFAULT_NAMED_HEADERS: dict[int, str] = {
    0: "Orden",
    1: "Fecha",
    2: "Identificacion",
    3: "Primer apellido",
    4: "Segundo apellido",
    5: "Primer nombre",
    6: "Segundo nombre",
    7: "Sexo",
    8: "Estado civil",
    9: "Escolaridad",
    10: "Lateralidad",
    11: "Fecha nacimiento",
    12: "Edad",
    14: "Cargo",
    15: "Tipo Examen",
    21: "Examenes practicados",
    22: "Visiometria",
    23: "Optometria",
    24: "Audiometria",
    25: "Espirometria",
    26: "Electro",
    27: "A.Osteomuscular",
    28: "A.Alturas",
    29: "A.Cardiovascular",
    30: "C.Medico Ocupacional",
    41: "Peso",
    42: "Talla",
    43: "IMC",
    44: "Interpretacion",
    45: "Actividad Fisica",
    46: "Alcohol",
    47: "Cigarrillo",
    48: "Accidentes de trabajo",
    49: "Enfermedades",
    107: "Osteomuscular",
    111: "Diagnostico 1(medico)",
    128: "Resultados",
    129: "Recomendaciones",
    131: "Tension",
    133: "Frec. Cardiaca",
    135: "Empresa",
    138: "Fecha examen",
    139: "Lugar nacimiento",
    150: "CIE10",
    153: "Estrato",
    156: "Unidad de gestion",
}

COLUMNAS_SABANA: tuple[str, ...] = tuple(
    _DEFAULT_NAMED_HEADERS.get(i, f"Col_{i + 1}")
    for i in range(TOTAL_COLUMNAS_SABANA)
)

CAMPOS_EXTRACCION: tuple[str, ...] = (
    "Orden",
    "Fecha",
    "Identificacion",
    "Primer_Apellido",
    "Segundo_Apellido",
    "Primer_Nombre",
    "Segundo_Nombre",
    "Nombre_Completo",
    "Sexo",
    "Estado_Civil",
    "Escolaridad",
    "Lateralidad",
    "Fecha_Nacimiento",
    "Edad",
    "Cargo",
    "Tipo_Examen",
    "Examenes_Practicados",
    "Visiometria",
    "Optometria",
    "Audiometria",
    "Espirometria",
    "Electro",
    "A_Osteomuscular",
    "A_Alturas",
    "A_Cardiovascular",
    "C_Medico_Ocupacional",
    "Peso_Kg",
    "Talla_M",
    "IMC",
    "Clasificacion_IMC",
    "Actividad_Fisica",
    "Alcohol",
    "Fuma",
    "Accidentes_Trabajo",
    "Enfermedades",
    "Osteomuscular",
    "Diagnostico_Principal",
    "Concepto_Aptitud",
    "Recomendaciones",
    "Tension_Arterial",
    "Frec_Cardiaca",
    "Empresa",
    "Fecha_Examen",
    "Lugar_Nacimiento",
    "CIE10_Principal",
    "Estrato",
)

# Catálogo estricto de exámenes: (clave_interna, nombre_exacto_sabana_mayus, patrones_regex)
_EXAMENES_CATALOGO: tuple[tuple[str, str, list[str]], ...] = (
    ("Visiometria", "VISIOMETRIA", [r"\bVISIOMETRIA\b"]),
    ("Optometria", "OPTOMETRIA", [r"\bOPTOMETRIA\b"]),
    ("Audiometria", "AUDIOMETRIA", [r"\bAUDIOMETRIA\b"]),
    ("Espirometria", "ESPIROMETRIA", [r"\bESPIROMETRIA\b"]),
    ("Electro", "ELECTROCARDIOGRAMA", [r"\bELECTROCARDIOGRAMA\b", r"\bELECTRO\b", r"\bEKG\b", r"\bECG\b"]),
    (
        "A_Osteomuscular",
        "ANEXO OSTEOMUSCULAR",
        [
            r"\bEVALUACION\s+OSTEOMUSCULAR\b",
            r"\bVALORACION\s+OSTEOMUSCULAR\b",
            r"\bEXAMEN\s+OSTEOMUSCULAR\b",
            r"\bENFASIS\s+OSTEOMUSCULAR\b",
            r"\bANEXO\s+OSTEOMUSCULAR\b",
            r"\bA\.?\s*OSTEOMUSCULAR\b",
        ],
    ),
    (
        "A_Alturas",
        "ANEXO ALTURAS",
        [
            r"\bTRABAJO\s+EN\s+ALTURAS\b",
            r"\bANEXO\s+ALTURAS\b",
            r"\bENFASIS\s+ALTURAS\b",
            r"\bEVALUACION\s+ALTURAS\b",
            r"\bCERTIFICADO\s+DE\s+ALTURAS\b",
            r"\bA\.?\s*ALTURAS\b",
        ],
    ),
    (
        "A_Cardiovascular",
        "ANEXO CARDIOVASCULAR",
        [
            r"\bEVALUACION\s+CARDIOVASCULAR\b",
            r"\bVALORACION\s+CARDIOVASCULAR\b",
            r"\bANEXO\s+CARDIOVASCULAR\b",
            r"\bENFASIS\s+CARDIOVASCULAR\b",
            r"\bA\.?\s*CARDIOVASCULAR\b",
        ],
    ),
    (
        "C_Medico_Ocupacional",
        "EXAMEN MEDICO OCUPACIONAL",
        [
            r"\bEVALUACION\s+MEDICA\s+OCUPACIONAL\b",
            r"\bEXAMEN\s+MEDICO\s+OCUPACIONAL\b",
            r"\bMEDICINA\s+LABORAL\b",
            r"\bMEDICINA\s+OCUPACIONAL\b",
            r"\bCONCEPTO\s+MEDICO\s+OCUPACIONAL\b",
            r"\bC\.?\s*MEDICO\s+OCUPACIONAL\b",
            r"\bMEDICINA\b",
        ],
    ),
)

_EXAM_SECTION_START_RE = re.compile(
    r"(?:EXAMEN\s*\|\s*CONCEPTO\s+ESPECIALIDAD|"
    r"EXAMEN\s+CONCEPTO\s+ESPECIALIDAD|"
    r"EXAMENES\s+(?:PRACTICADOS|REALIZADOS|COMPLEMENTARIOS|OCUPACIONALES)|"
    r"RESULTADOS\s+DE\s+EXAMENES(?:\s+PRACTICADOS|\s+COMPLEMENTARIOS)?|"
    r"PARACLINICOS(?:\s+REALIZADOS)?|"
    r"PRUEBAS\s+COMPLEMENTARIAS)",
    re.IGNORECASE,
)

_EXAM_SECTION_END_RE = re.compile(
    r"^(?:IMPRESION\s+DIAGNOSTICA|CONCEPTO\s+DE\s+APTITUD|RECOMENDACIONES|"
    r"RESTRICCIONES|OBSERVACIONES\s+FINALES|FIRMA\s+DEL\s+MEDICO|FIRMA\s+DEL\s+TRABAJADOR)\b",
    re.IGNORECASE,
)

_EXAM_NEGATION_RE = re.compile(
    r"\b(?:NO\s+APLICA|NO\s+REALIZADO|NO\s+PRACTICADO|NO\s+REQUIERE|PENDIENTE)\b",
    re.IGNORECASE,
)

_OSTEOMUSCULAR_POSITIVO_RE = re.compile(
    r"(?:OSTEOMUSCULAR|EVALUACION\s+OSTEOMUSCULAR)[^\n]{0,60}?"
    r"\b(CASO\s+POSITIVO|CASO\s+SOSPECHOSO|HALLAZGO\s+POSITIVO|ALTERADO|PATOLOGIC[OA]|ANORMAL)\b",
    re.IGNORECASE,
)

_ESTRATO_MAP: dict[str, str] = {
    "1": "1. BAJO-BAJO",
    "2": "2. BAJO",
    "3": "3. MEDIO BAJO",
    "4": "4. MEDIO",
    "5": "5. MEDIO ALTO",
    "6": "6. ALTO",
}

PdfSource = Union[bytes, bytearray, io.IOBase, str, Path]

_SIMEDI_MARKERS_RE = re.compile(
    r"(?:\bSIMEDI\b|SISTEMA\s+DE\s+INFORMACI[OÓ]N\s+M[EÉ]DICA|"
    r"HISTORIA\s+CL[IÍ]NICA\s+OCUPACIONAL.*SIMEDI|"
    r"Fecha\s+y\s+hora\s+de\s+realizaci[oó]n\s+del\s+examen|"
    r"Impresi[oó]n\s+Diagn[oó]stica\s*-\s*CIE10)",
    re.IGNORECASE | re.DOTALL,
)

_CIE10_CODE_RE = re.compile(
    r"(?<!CIE)(?<!CIE-)(?<!CIE\s)\b([A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?)\b"
)

_NEXT_FIELD_STOP = (
    r"(?=\s{2,}|\t|\r|\n|$|"
    r"(?:Fecha|Tipo|Documento|Identificaci[oó]n|C[eé]dula|Nombre|Paciente|Sexo|G[eé]nero|"
    r"Edad|Estado\s+Civil|AFP|EPS|ARL|Escolaridad|Profesi[oó]n|Lateralidad|Dominancia|"
    r"Ciudad|Municipio|Lugar\s+de\s+nacimiento|Empresa|Cargo|[AÁ]rea|Antig[uü]edad|Estrato|"
    r"Peso|Talla|IMC|Tensi[oó]n|Frec(?:uencia)?|Fuma|Cigarrillo|Tipo\s+de\s+Fumador|Alcohol|"
    r"Actividad|Accidentes|Enfermedades|Cantidad|Frecuencia|CIE|Diagn[oó]stico|"
    r"Concepto|Resultados|Recomendaciones|Restricciones|SVE|Sistemas)\s*[:\-])"
)


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def limpiar_celda(valor: Any) -> str:
    """Limpia un valor de celda eliminando saltos de línea, tabs y espacios redundantes."""
    if valor is None:
        return ""
    texto = str(valor).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return re.sub(r"\s+", " ", texto).strip()


# ---------------------------------------------------------------------------
# Normalizadores estrictos de catálogo corto
# ---------------------------------------------------------------------------


def _limpiar_cie10(valor: str) -> str:
    limpio = limpiar_celda(valor).upper()
    if not limpio:
        return ""
    sin_etiqueta = re.sub(r"\bCIE[\-\s]?10\b", " ", limpio, flags=re.IGNORECASE)
    match = _CIE10_CODE_RE.search(sin_etiqueta)
    if not match:
        return ""
    codigo = match.group(1).upper()
    if codigo in {"CIE10", "CIE"} or codigo.startswith("CIE"):
        return ""
    return codigo


def _parse_date_flexible(raw: str, prefer_mdy: bool = False) -> Optional[date]:
    limpio = limpiar_celda(raw)
    if not limpio:
        return None
    m = re.match(r"^(\d{1,4})[/\-\.](\d{1,2})[/\-\.](\d{1,4})$", limpio)
    if not m:
        return None
    p1, p2, p3 = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        if p1 >= 1900:
            return date(p1, p2, p3)
        year = p3 if p3 >= 1900 else (1900 + p3 if p3 >= 30 else 2000 + p3)
        if p2 > 12:
            return date(year, p1, p2)
        if p1 > 12:
            return date(year, p2, p1)
        if prefer_mdy:
            return date(year, p1, p2)
        return date(year, p2, p1)
    except ValueError:
        return None


def _format_iso_date(raw: str, prefer_mdy: bool = False) -> str:
    parsed = _parse_date_flexible(raw, prefer_mdy=prefer_mdy)
    return parsed.isoformat() if parsed else ""


def _calcular_edad(d_birth: Optional[date], d_exam: Optional[date]) -> str:
    if d_birth is None or d_exam is None or d_birth > d_exam:
        return ""
    edad = d_exam.year - d_birth.year - ((d_exam.month, d_exam.day) < (d_birth.month, d_birth.day))
    return str(edad) if 0 < edad < 120 else ""


def _normalizar_sexo(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain:
        return ""
    if re.search(r"\b(?:MASCULINO|HOMBRE|M)\b", plain):
        return "M"
    if re.search(r"\b(?:FEMENINO|MUJER|F)\b", plain):
        return "F"
    return ""


def _normalizar_estado_civil(valor: str) -> str:
    limpio = limpiar_celda(valor)
    if not limpio or len(limpio) > 25:
        return ""
    plain = _strip_accents(limpio).upper()
    if "UNION" in plain and "LIBRE" in plain:
        return "UNION LIBRE"
    if "SOLTER" in plain:
        return "SOLTERO(A)"
    if "CASAD" in plain:
        return "CASADO(A)"
    if "DIVORCIAD" in plain or "SEPARAD" in plain:
        return "DIVORCIADO(A)"
    if "VIUD" in plain:
        return "VIUDO(A)"
    return ""


def _normalizar_escolaridad(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain or len(plain) > 45:
        return ""
    if any(k in plain for k in ("ESPECIALI", "POSGRADO", "POSTGRADO", "MAESTRIA", "DOCTORADO")):
        return "ESPECIALISTA"
    if any(k in plain for k in ("PROFESIONAL", "UNIVERSIT", "PREGRADO")):
        return "PROFESIONAL"
    if "TECNOLOG" in plain:
        return "TECNOLOGO"
    if "TECNIC" in plain:
        return "TECNICO"
    if any(k in plain for k in ("SECUNDAR", "BACHILLER", "MEDIA")):
        return "SECUNDARIA"
    if "PRIMAR" in plain:
        return "PRIMARIA"
    return ""


def _normalizar_lateralidad(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain:
        return ""
    if any(k in plain for k in ("DERECH", "DIESTR")):
        return "Diestro"
    if any(k in plain for k in ("IZQUIERD", "ZURD")):
        return "Zurdo"
    return ""


def _normalizar_si_no(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain:
        return ""
    if re.match(r"^(?:NO|NINGUN[OA]?|NIEGA|N|0|SEDENTARI[OA]|NUNCA)\b", plain):
        return "No"
    if re.match(r"^(?:SI|S|OCASIONAL|FRECUENTE|REGULAR|ACTIVO|DIARIO|[1-9])", plain):
        return "Si"
    return ""


def _normalizar_consumo(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain:
        return ""
    if plain in {"-", "N/A", "NA", "NO APLICA"}:
        return "-"
    if any(k in plain for k in ("EXFUMADOR", "EXCONSUMIDOR", "EX-FUMADOR", "EX FUMADOR", "DEJO DE")):
        return "Exconsumidor"
    if re.search(r"\b(?:NO\s+FUMADOR|NO\s+BEBE|NO\s+CONSUME|NO\s+CONSUMIDOR|NIEGA|NUNCA|NINGUNO)\b", plain) or plain == "NO":
        return "No Consumidor"
    if any(k in plain for k in ("CONSUMIDOR", "FUMADOR", "OCASIONAL", "FRECUENTE", "SOCIAL", "ACTIVO", "DIARIO")) or plain == "SI":
        return "Consumidor Actual"
    return ""


def _normalizar_interpretacion_imc(valor: str, imc_num: Optional[float]) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if "BAJO" in plain:
        return "BAJO PESO"
    if "OBESIDAD" in plain:
        return "OBESIDAD"
    if "SOBREPESO" in plain:
        return "SOBREPESO"
    if "NORMAL" in plain or "ADECUADO" in plain:
        return "NORMAL"
    if imc_num is not None:
        if imc_num < 18.5:
            return "BAJO PESO"
        if imc_num < 25.0:
            return "NORMAL"
        if imc_num < 30.0:
            return "SOBREPESO"
        return "OBESIDAD"
    return ""


def _normalizar_resultados(valor: str) -> str:
    plain = _strip_accents(limpiar_celda(valor)).upper()
    if not plain:
        return ""
    if "SIN RESTRICCIONES" in plain:
        return "Sin Restricciones"
    if "SIN RECOMENDACIONES" in plain:
        return "Sin Recomendaciones"
    if "CON RECOMENDACIONES" in plain or "CON RESTRICCIONES" in plain:
        return "Con Recomendaciones"
    if any(k in plain for k in ("SATISFACTORIO", "PUEDE DESEMPENAR EL CARGO", "APTO")):
        return "Satisfactorio"
    return ""


def _normalizar_estrato(valor: str) -> str:
    m = re.search(r"\b([1-6])\b", limpiar_celda(valor))
    if not m:
        return ""
    return _ESTRATO_MAP.get(m.group(1), "")


# ---------------------------------------------------------------------------
# Extracción de PDF + OCR liviano para Sexo en página 1
# ---------------------------------------------------------------------------


def _abrir_pdf_stream(fuente: PdfSource) -> Any:
    if isinstance(fuente, (bytes, bytearray)):
        return io.BytesIO(fuente)
    if isinstance(fuente, (str, Path)):
        return Path(fuente)
    return fuente


def _extraer_texto_pdf(fuente: PdfSource) -> str:
    """Extrae el texto plano de un PDF completamente en memoria usando `pdfplumber`."""
    stream = _abrir_pdf_stream(fuente)
    paginas: list[str] = []
    try:
        with pdfplumber.open(stream) as pdf:
            for page in pdf.pages:
                text = page.extract_text(layout=False) or ""
                if text.strip():
                    paginas.append(text)
                else:
                    tables = page.extract_tables() or []
                    for table in tables:
                        for row in table:
                            celdas = [limpiar_celda(c) for c in row if c]
                            if celdas:
                                paginas.append(" | ".join(celdas))
    except Exception as exc:
        raise ValueError(
            "No se pudo leer el archivo PDF. Verifica que no esté corrupto o cifrado."
        ) from exc

    return "\n".join(paginas)


def _extraer_sexo_ocr_pagina1(fuente: PdfSource) -> str:
    """Aplica OCR liviano únicamente al recorte superior de la página 1 para leer `Sexo`."""
    if pytesseract is None:
        return ""
    try:
        stream = _abrir_pdf_stream(fuente)
        with pdfplumber.open(stream) as pdf:
            if not pdf.pages:
                return ""
            page = pdf.pages[0]
            # Recorte liviano al tercio superior de la página 1 (cabecera de identificación)
            crop_bbox = (0, 0, page.width, min(page.height, page.height * 0.38))
            cropped = page.crop(crop_bbox)
            pil_image = cropped.to_image(resolution=200).original
            ocr_text = pytesseract.image_to_string(pil_image, config="--psm 6")
    except Exception:
        return ""

    if not ocr_text:
        return ""

    # Priorizar etiqueta explícita Sexo/Género en el OCR del encabezado
    explicit = re.search(
        r"\b(?:Sexo|G[eé]nero)\s*[:\-]?\s*(Masculino|Femenino|Hombre|Mujer|M|F)\b",
        ocr_text,
        re.IGNORECASE,
    )
    if explicit:
        return _normalizar_sexo(explicit.group(1))

    # Respaldo en el recorte superior si aparece MASCULINO o FEMENINO
    plain = _strip_accents(ocr_text).upper()
    if re.search(r"\bMASCULINO\b", plain):
        return "M"
    if re.search(r"\bFEMENINO\b", plain):
        return "F"
    return ""


def _extraer_impresion_diagnostica(texto: str) -> tuple[str, str]:
    """Lee la sección `Impresión Diagnóstica - CIE10`, saltando la fila de encabezados."""
    section_re = re.compile(
        r"Impresi[oó]n\s+Diagn[oó]stica(?:\s*[\-–]\s*CIE[\-\s]?10)?\s*:?",
        re.IGNORECASE,
    )
    match = section_re.search(texto)
    if not match:
        return "", ""

    tail = texto[match.end() : match.end() + 1200]
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]

    for ln in lines[:12]:
        plain = _strip_accents(ln).upper()
        if re.search(r"\bCODIGO\b", plain) and re.search(r"\bDIAGNOSTIC", plain):
            continue
        if plain in {"CIE10", "CIE-10", "CODIGO:", "DIAGNOSTICO:"}:
            continue
        if re.match(
            r"^(?:CONCEPTO\s+DE\s+APTITUD|RECOMENDACIONES|RESTRICCIONES|OBSERVACIONES|FIRMA)\b",
            plain,
        ):
            break

        row_match = re.match(
            r"^(?:CIE[\-\s]?10\s*[:\-]?\s*)?([A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?)\b\s*[\-–:|]?\s*(.*)$",
            ln,
            re.IGNORECASE,
        )
        if row_match:
            codigo = _limpiar_cie10(row_match.group(1))
            if not codigo:
                continue
            diag = limpiar_celda(row_match.group(2))
            diag = re.sub(
                r"\s+(?:Principal|Relacionado|Confirmado(?:\s+nuevo|\s+repetido)?|"
                r"Impresi[oó]n\s+diagn[oó]stica|Nuevo|Repetido|P|R)\s*$",
                "",
                diag,
                flags=re.IGNORECASE,
            ).strip(" -–:|")
            return codigo, diag

    return "", ""


def _extraer_concepto_aptitud_raw(texto: str) -> str:
    """Extrae el texto bruto del concepto de aptitud para luego normalizarlo al catálogo corto."""
    multiline = re.search(
        r"CONCEPTO\s+DE\s+APTITUD[^\n]*\n(?:\s*\n)*\s*([^\n]+)",
        texto,
        re.IGNORECASE,
    )
    if multiline:
        candidato = limpiar_celda(multiline.group(1))
        plain = _strip_accents(candidato).upper()
        if candidato and not re.match(
            r"^(?:RECOMENDACIONES|RESTRICCIONES|OBSERVACIONES|FIRMA)\b", plain
        ):
            candidato = re.sub(
                r"^(?:Concepto(?:\s+m[eé]dico)?|Resultado)\s*[:\-]\s*",
                "",
                candidato,
                flags=re.IGNORECASE,
            )
            if candidato:
                return limpiar_celda(candidato)

    return _match_first(
        texto,
        [
            r"(?:Concepto\s+(?:m[eé]dico\s+ocupacional|de\s+aptitud|ocupacional)|Resultados)\s*[:\-]\s*([^\n]+)",
            r"\b(PUEDE\s+DESEMPE[NÑ]AR\s+EL\s+CARGO[^\n]*|APTO\s+SIN\s+RESTRICCIONES|APTO\s+CON\s+RECOMENDACIONES|APTO\s+CON\s+RESTRICCIONES|SIN\s+RECOMENDACIONES|SATISFACTORIO)\b",
        ],
    )


def _detectar_examenes_estricto(texto: str) -> dict[str, str]:
    """Busca exámenes ÚNICAMENTE dentro de la sección/tabla de exámenes realizados/complementarios."""
    plain_full = _strip_accents(texto).upper()
    resultado: dict[str, str] = {clave: "" for clave, _, _ in _EXAMENES_CATALOGO}
    resultado["Examenes_Practicados"] = ""

    sec_match = _EXAM_SECTION_START_RE.search(plain_full)
    if sec_match is None:
        return resultado

    tail = plain_full[sec_match.start() :]
    lineas_seccion: list[str] = []
    for idx, ln in enumerate(tail.splitlines()):
        stripped = ln.strip()
        if not stripped:
            continue
        if idx > 0 and _EXAM_SECTION_END_RE.match(stripped):
            break
        if _EXAM_NEGATION_RE.search(stripped):
            continue
        lineas_seccion.append(stripped)

    bloque_seccion = "\n".join(lineas_seccion)
    if not bloque_seccion:
        return resultado

    nombres_detectados: list[str] = []
    for clave, nombre_sabana, patrones in _EXAMENES_CATALOGO:
        if any(re.search(pat, bloque_seccion) for pat in patrones):
            resultado[clave] = "X"
            nombres_detectados.append(nombre_sabana)

    resultado["Examenes_Practicados"] = ", ".join(nombres_detectados)
    return resultado


def _detectar_osteomuscular(texto: str) -> str:
    """Único valor por defecto permitido: `Caso Descartado` salvo hallazgo positivo explícito."""
    plain_full = _strip_accents(texto).upper()
    osteo_pos = _OSTEOMUSCULAR_POSITIVO_RE.search(plain_full)
    if osteo_pos:
        return osteo_pos.group(1).title()
    return "Caso Descartado"


def _construir_fila_tsv_157(
    datos: dict[str, str],
    encabezados_sabana: Optional[list[str]] = None,
) -> str:
    """Construye la fila TSV alineada exactamente a las 157 columnas (col A..FA)."""
    total_cols = max(
        TOTAL_COLUMNAS_SABANA,
        len(encabezados_sabana) if encabezados_sabana else TOTAL_COLUMNAS_SABANA,
    )
    celdas = [""] * total_cols
    for campo, idx in SABANA_FIELD_INDEX_MAP.items():
        if idx < total_cols:
            celdas[idx] = limpiar_celda(datos.get(campo, ""))
    return "\t".join(celdas)


def _match_first(texto: str, patrones: list[str], flags: int = re.IGNORECASE) -> str:
    for patron in patrones:
        match = re.search(patron, texto, flags)
        if match:
            grupo = match.group(1) if match.lastindex else match.group(0)
            limpio = limpiar_celda(grupo)
            if limpio:
                return limpio
    return ""


def _dividir_nombre_completo(nombre_completo: str) -> tuple[str, str, str, str]:
    partes = [p for p in limpiar_celda(nombre_completo).split(" ") if p]
    if not partes:
        return "", "", "", ""
    if len(partes) == 1:
        return "", "", partes[0], ""
    if len(partes) == 2:
        return partes[1], "", partes[0], ""
    if len(partes) == 3:
        return partes[1], partes[2], partes[0], ""
    return partes[-2], partes[-1], partes[0], " ".join(partes[1:-2])


def _tiene_identificacion_valida(identificacion: str) -> bool:
    digitos = re.sub(r"\D", "", identificacion or "")
    return len(digitos) >= 5


def _normalizar_datos_derivados(datos: dict[str, str]) -> dict[str, str]:
    """Aplica la normalización obligatoria al catálogo corto de la sábana real."""
    resultado = {col: limpiar_celda(datos.get(col, "")) for col in CAMPOS_EXTRACCION}

    # Identificación limpia
    if resultado["Identificacion"]:
        resultado["Identificacion"] = re.sub(r"[^\dA-Za-z\-]", "", resultado["Identificacion"])

    # Validación anti-basura: sin identificación válida, devolver todo vacío (sin defaults ni X)
    if not _tiene_identificacion_valida(resultado["Identificacion"]):
        return {col: "" for col in CAMPOS_EXTRACCION}

    # Nombres y apellidos
    if resultado["Nombre_Completo"] and not (
        resultado["Primer_Apellido"] or resultado["Primer_Nombre"]
    ):
        pa, sa, pn, sn = _dividir_nombre_completo(resultado["Nombre_Completo"])
        resultado["Primer_Apellido"] = pa
        resultado["Segundo_Apellido"] = sa
        resultado["Primer_Nombre"] = pn
        resultado["Segundo_Nombre"] = sn
    elif not resultado["Nombre_Completo"] and (
        resultado["Primer_Nombre"] or resultado["Primer_Apellido"]
    ):
        resultado["Nombre_Completo"] = limpiar_celda(
            " ".join(
                p
                for p in (
                    resultado["Primer_Nombre"],
                    resultado["Segundo_Nombre"],
                    resultado["Primer_Apellido"],
                    resultado["Segundo_Apellido"],
                )
                if p
            )
        )

    # Fechas -> siempre YYYY-MM-DD
    raw_exam = resultado["Fecha_Examen"] or resultado["Fecha"]
    prefer_mdy = False
    m_exam = re.match(r"^(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})$", raw_exam)
    if m_exam and int(m_exam.group(2)) > 12:
        prefer_mdy = True

    d_exam = _parse_date_flexible(raw_exam, prefer_mdy=prefer_mdy)
    d_birth = _parse_date_flexible(resultado["Fecha_Nacimiento"], prefer_mdy=prefer_mdy)

    resultado["Fecha_Examen"] = d_exam.isoformat() if d_exam else ""
    resultado["Fecha"] = resultado["Fecha_Examen"]
    resultado["Fecha_Nacimiento"] = d_birth.isoformat() if d_birth else ""

    # Edad: fallback automático Fecha_Nacimiento vs Fecha_Examen
    if not resultado["Edad"] or resultado["Edad"] == "0":
        edad_calc = _calcular_edad(d_birth, d_exam)
        resultado["Edad"] = edad_calc

    # Catálogos estrictos
    resultado["Sexo"] = _normalizar_sexo(resultado["Sexo"])
    resultado["Estado_Civil"] = _normalizar_estado_civil(resultado["Estado_Civil"])
    resultado["Escolaridad"] = _normalizar_escolaridad(resultado["Escolaridad"])
    resultado["Lateralidad"] = _normalizar_lateralidad(resultado["Lateralidad"])
    resultado["Actividad_Fisica"] = _normalizar_si_no(resultado["Actividad_Fisica"])
    resultado["Accidentes_Trabajo"] = _normalizar_si_no(resultado["Accidentes_Trabajo"])
    resultado["Enfermedades"] = _normalizar_si_no(resultado["Enfermedades"])
    resultado["Alcohol"] = _normalizar_consumo(resultado["Alcohol"])
    resultado["Fuma"] = _normalizar_consumo(resultado["Fuma"])
    resultado["Concepto_Aptitud"] = _normalizar_resultados(resultado["Concepto_Aptitud"])
    resultado["Estrato"] = _normalizar_estrato(resultado["Estrato"])

    # Talla SIEMPRE en metros con punto decimal (ej. 173 cm -> 1.73)
    peso_num: Optional[float] = None
    talla_m: Optional[float] = None
    try:
        if resultado["Peso_Kg"]:
            peso_num = float(resultado["Peso_Kg"].replace(",", "."))
            resultado["Peso_Kg"] = f"{peso_num:g}"
    except ValueError:
        peso_num = None
        resultado["Peso_Kg"] = ""

    try:
        if resultado["Talla_M"]:
            raw_talla = float(resultado["Talla_M"].replace(",", "."))
            if raw_talla >= 80.0:
                talla_m = raw_talla / 100.0
            elif 0.8 <= raw_talla <= 2.5:
                talla_m = raw_talla
            if talla_m is not None:
                resultado["Talla_M"] = f"{talla_m:.2f}"
            else:
                resultado["Talla_M"] = ""
    except ValueError:
        talla_m = None
        resultado["Talla_M"] = ""

    # IMC + Interpretacion (BAJO PESO / NORMAL / SOBREPESO / OBESIDAD)
    imc_num: Optional[float] = None
    if resultado["IMC"]:
        try:
            imc_num = float(resultado["IMC"].replace(",", "."))
            resultado["IMC"] = f"{imc_num:.2f}"
        except ValueError:
            imc_num = None
            resultado["IMC"] = ""
    elif peso_num and talla_m and talla_m > 0:
        imc_num = round(peso_num / (talla_m * talla_m), 2)
        resultado["IMC"] = f"{imc_num:.2f}"

    resultado["Clasificacion_IMC"] = _normalizar_interpretacion_imc(
        resultado["Clasificacion_IMC"], imc_num
    )

    # CIE10 real
    if resultado["CIE10_Principal"]:
        resultado["CIE10_Principal"] = _limpiar_cie10(resultado["CIE10_Principal"])

    # Único valor por defecto permitido: Osteomuscular = Caso Descartado
    if not resultado["Osteomuscular"]:
        resultado["Osteomuscular"] = "Caso Descartado"

    return resultado


def extraer_simedi(texto: str) -> Optional[dict[str, str]]:
    """Capa 1: extrae campos estructurados desde historias clínicas en plantilla SIMEDI."""
    if not texto or not _SIMEDI_MARKERS_RE.search(texto):
        return None

    patrones_simedi: dict[str, list[str]] = {
        "Orden": [
            r"\b(?:Orden|Nro\.?\s*Orden|N[uú]mero\s+de\s+orden)\s*[:\-#]\s*([A-Za-z0-9\-]+)",
        ],
        "Fecha": [
            r"Fecha\s+y\s+hora\s+de\s+realizaci[oó]n\s+del\s+examen\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"Fecha\s+y\s+Lugar\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"(?:Fecha\s+(?:de\s+)?(?:atenci[oó]n|examen|evaluaci[oó]n|consulta))\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
        ],
        "Fecha_Examen": [
            r"Fecha\s+y\s+hora\s+de\s+realizaci[oó]n\s+del\s+examen\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"Fecha\s+y\s+Lugar\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"(?:Fecha\s+(?:de\s+)?(?:atenci[oó]n|examen|evaluaci[oó]n|consulta))\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
        ],
        "Tipo_Examen": [
            rf"(?:Tipo\s+de\s+examen|Tipo\s+de\s+evaluaci[oó]n|[EÉ]nfasis\s+del\s+examen)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Identificacion": [
            r"(?:Identificaci[oó]n|N[uú]mero\s+de\s+documento|Documento|C\.?C\.?)\s*[:\-#]\s*([0-9\.\-]{5,18})",
        ],
        "Primer_Apellido": [
            rf"(?:Primer\s+apellido)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Segundo_Apellido": [
            rf"(?:Segundo\s+apellido)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Primer_Nombre": [
            rf"(?:Primer\s+nombre)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Segundo_Nombre": [
            rf"(?:Segundo\s+nombre)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Nombre_Completo": [
            rf"(?:Nombre(?:s)?(?:\s+y\s+apellidos|\s+completo)?|Paciente|Trabajador)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{4,90}}?){_NEXT_FIELD_STOP}",
        ],
        "Sexo": [
            r"\b(?:Sexo|G[eé]nero)\s*[:\-]\s*(Masculino|Femenino|Hombre|Mujer|M|F)\b",
        ],
        "Estado_Civil": [
            r"(?:Estado\s+civil)\s*[:\-]\s*([^\n]+?)(?=\s*(?:AFP|EPS|ARL|Fondo|Escolaridad|Profesi[oó]n|Hijos|Personas)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
        ],
        "Escolaridad": [
            r"(?:Escolaridad|Nivel\s+educativo)\s*[:\-]\s*([^\n]+?)(?=\s*(?:Profesi[oó]n|Ocupaci[oó]n|Cargo|Estado\s+civil|Estrato|AFP|EPS)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
        ],
        "Lateralidad": [
            rf"(?:Lateralidad|Dominancia(?:\s+manual)?)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Fecha_Nacimiento": [
            r"Fecha\s+y\s+Lugar\s+de\s+(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
            r"(?:Fecha\s+(?:de\s+)?nacimiento|F\.\s*Nacimiento)\s*[:\-]\s*(\d{1,4}[/\-]\d{1,2}[/\-]\d{2,4})",
        ],
        "Lugar_Nacimiento": [
            rf"Fecha\s+y\s+Lugar\s+de\s+\d{{1,4}}[/\-]\d{{1,2}}[/\-]\d{{2,4}}[^\n]*\n\s*Nacimiento\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
            rf"(?:^|\n)\s*Nacimiento\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
            rf"(?:Lugar\s+(?:de\s+)?nacimiento|Ciudad\s+(?:de\s+)?nacimiento|Municipio\s+(?:de\s+)?nacimiento)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Edad": [
            r"\bEdad\s*:\s*(\d{1,3})\b",
        ],
        "Cargo": [
            r"(?:Cargo(?:\s+actual)?|Ocupaci[oó]n)\s*[:\-]\s*([^\n]+?)(?=\s*[\-–]\s*Descripci[oó]n\s+del\b|\s*(?:[AÁ]rea|Antig[uü]edad|Tipo\s+de\s+examen|Fecha|Jornada|Turno)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
        ],
        "Peso_Kg": [
            r"\b(?:Peso)\s*[:\-]\s*(\d{2,3}(?:[\.,]\d{1,2})?)\s*(?:kg|kilos?)?",
        ],
        "Talla_M": [
            r"\b(?:Talla|Estatura)\s*[:\-]\s*(\d(?:[\.,]\d{2})|\d{2,3}(?:[\.,]\d{1,2})?)\s*(?:cm|m|mts?)?",
        ],
        "IMC": [
            r"\b(?:IMC|[IÍ]ndice\s+de\s+masa\s+corporal)\s*[:\-]\s*(\d{1,2}(?:[\.,]\d{1,2})?)",
        ],
        "Clasificacion_IMC": [
            rf"(?:Clasificaci[oó]n\s+IMC|Interpretaci[oó]n(?:\s+IMC)?)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Actividad_Fisica": [
            rf"(?:Actividad\s+f[ií]sica|Ejercicio|Deporte)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Alcohol": [
            r"(?:Alcohol|Consumo\s+de\s+alcohol|Licor)\s*[:\-]\s*([^\n]+?)(?=\s*[\-–]?\s*¿?\s*Ha\s+tenido\s+problemas\s+con\s+la\s+bebida\s*\??\s*:?|\s*(?:Fuma|Cigarrillo|Tipo\s+de\s+Fumador|Tabaquismo|Actividad\s+f[ií]sica|Frecuencia)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
        ],
        "Fuma": [
            rf"(?:Tipo\s+de\s+Fumador|Cigarrillo|Fuma|Tabaquismo|H[aá]bito\s+de\s+fumar)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Accidentes_Trabajo": [
            rf"(?:Accidentes?\s+de\s+trabajo|Accidente\s+laboral|AT)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Enfermedades": [
            rf"(?:Enfermedad(?:es)?\s+laboral(?:es)?|Enfermedad(?:es)?\s+profesional(?:es)?|Enfermedades)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Recomendaciones": [
            r"(?:Recomendaciones(?:\s+m[eé]dicas|\s+laborales)?)\s*[:\-]\s*([^\n]+)",
        ],
        "Tension_Arterial": [
            r"(?:Tensi[oó]n(?:\s+arterial)?|Presi[oó]n\s+arterial|T\.?A\.?)\s*[:\-]\s*(\d{2,3}\s*/\s*\d{2,3})",
        ],
        "Frec_Cardiaca": [
            r"(?:Frec(?:uencia)?\.?\s*card[ií]aca|F\.?C\.?)\s*[:\-]\s*(\d{2,3})\s*(?:lpm|x\s*min|lat)?",
        ],
        "Empresa": [
            rf"(?:Empresa|Raz[oó]n\s+social|Empleador)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Estrato": [
            r"\b(?:Estrato(?:\s+socioecon[oó]mico)?)\s*[:\-]\s*([1-6])\b",
        ],
    }

    extraidos: dict[str, str] = {}
    for col in CAMPOS_EXTRACCION:
        extraidos[col] = _match_first(texto, patrones_simedi.get(col, []))

    cie10_sec, diag_sec = _extraer_impresion_diagnostica(texto)
    extraidos["CIE10_Principal"] = cie10_sec or _match_first(
        texto,
        [
            r"(?:CIE[\-\s]?10(?:\s+principal)?|C[oó]digo\s+CIE[\-\s]?10)\s*[:\-]?\s*(?:CIE[\-\s]?10\s*[:\-]?\s*)?([A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?)\b",
        ],
    )
    extraidos["Diagnostico_Principal"] = diag_sec or _match_first(
        texto,
        [
            r"(?:Diagn[oó]stico\s+(?:1\s*\(m[eé]dico\)|principal)|Impresi[oó]n\s+diagn[oó]stica)\s*[:\-]\s*(?:(?:CIE[\-\s]?10\s*[:\-]?\s*)?[A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?\s*[\-–:]?\s*)?([^\n]+)",
        ],
    )

    extraidos["Concepto_Aptitud"] = _extraer_concepto_aptitud_raw(texto)

    if _tiene_identificacion_valida(extraidos["Identificacion"]):
        extraidos.update(_detectar_examenes_estricto(texto))
        extraidos["Osteomuscular"] = _detectar_osteomuscular(texto)

    normalizados = _normalizar_datos_derivados(extraidos)
    if not _tiene_identificacion_valida(normalizados["Identificacion"]):
        return None

    return normalizados


def extraer_generico(texto: str) -> dict[str, str]:
    """Capa 2: extractor genérico por sinónimos y patrones clínicos (sin API key ni LLM)."""
    sinonimos: dict[str, list[str]] = {
        "Orden": [
            r"\b(?:orden|nro\.?\s*orden|n[uú]mero\s+de\s+orden)\s*[:\-#]?\s*([A-Za-z0-9\-]+)",
        ],
        "Fecha": [
            r"fecha\s+y\s+hora\s+de\s+realizaci[oó]n\s+del\s+examen\s*[:\-]\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"fecha\s+y\s+lugar\s*[:\-]\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"(?:fecha(?:\s+de)?\s+(?:examen|atenci[oó]n|evaluaci[oó]n|consulta|certificado|emisi[oó]n))\s*[:\-]?\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b",
        ],
        "Fecha_Examen": [
            r"fecha\s+y\s+hora\s+de\s+realizaci[oó]n\s+del\s+examen\s*[:\-]\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"fecha\s+y\s+lugar\s*[:\-]\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"(?:fecha(?:\s+de)?\s+(?:examen|atenci[oó]n|evaluaci[oó]n|consulta|certificado|emisi[oó]n))\s*[:\-]?\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b",
        ],
        "Tipo_Examen": [
            rf"(?:tipo\s+(?:de\s+)?(?:examen|evaluaci[oó]n|consulta)|motivo\s+de\s+evaluaci[oó]n|clase\s+de\s+examen)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
            r"\b(INGRESO|PRE[\-\s]?INGRESO|PERI[OÓ]DICO|EGRESO|RETIRO|POST[\-\s]?INCAPACIDAD|REUBICACI[OÓ]N|ALTURAS)\b",
        ],
        "Identificacion": [
            r"(?:identificaci[oó]n|documento(?:\s+de\s+identidad)?|c[eé]dula|nro\.?\s*doc|c\.?c\.?)\s*(?:n[o°º\.]*)?\s*[:\-#]?\s*([0-9\.\-]{5,18})",
        ],
        "Primer_Apellido": [
            rf"(?:primer\s+apellido)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Segundo_Apellido": [
            rf"(?:segundo\s+apellido)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Primer_Nombre": [
            rf"(?:primer\s+nombre)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Segundo_Nombre": [
            rf"(?:segundo\s+nombre)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{2,40}}?){_NEXT_FIELD_STOP}",
        ],
        "Nombre_Completo": [
            rf"(?:nombre(?:\s+completo|\s+y\s+apellidos?)?|apellidos?\s+y\s+nombres?|paciente|trabajador|evaluado|aspirante)\s*[:\-]\s*([A-ZÁÉÍÓÚÑa-záéíóúñ\s]{{4,90}}?){_NEXT_FIELD_STOP}",
        ],
        "Sexo": [
            r"\b(?:sexo|g[eé]nero)\s*[:\-]\s*(Masculino|Femenino|Hombre|Mujer|M|F)\b",
        ],
        "Estado_Civil": [
            r"(?:estado\s+civil)\s*[:\-]\s*([^\n]+?)(?=\s*(?:AFP|EPS|ARL|Escolaridad|Profesi[oó]n)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
            r"\b(Soltero|Soltera|Casado|Casada|Uni[oó]n\s+libre|Divorciado|Divorciada|Viudo|Viuda|Separado|Separada)\b",
        ],
        "Escolaridad": [
            r"(?:escolaridad|nivel\s+(?:educativo|acad[eé]mico|de\s+estudio)|formaci[oó]n)\s*[:\-]\s*([^\n]+?)(?=\s*(?:Profesi[oó]n|Ocupaci[oó]n|Cargo|Estrato)\s*[:\-]|\s{2,}|\t|\r|\n|$)",
        ],
        "Lateralidad": [
            rf"(?:lateralidad|dominancia(?:\s+manual)?)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Fecha_Nacimiento": [
            r"fecha\s+y\s+lugar\s+de\s+(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"(?:fecha\s+(?:de\s+)?nacimiento|f\.?\s*nac(?:imiento)?)\s*[:\-]?\s*(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
        ],
        "Lugar_Nacimiento": [
            rf"fecha\s+y\s+lugar\s+de\s+\d{{1,4}}[/\-\.]\d{{1,2}}[/\-\.]\d{{2,4}}[^\n]*\n\s*nacimiento\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
            rf"(?:^|\n)\s*nacimiento\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
            rf"(?:lugar\s+(?:de\s+)?nacimiento|ciudad\s+(?:de\s+)?nacimiento|municipio\s+(?:de\s+)?nacimiento)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Edad": [
            r"\bEdad\s*:\s*(\d{1,3})\b",
            r"\b(\d{2})\s+a[nñ]os\b",
        ],
        "Cargo": [
            r"(?:cargo(?:\s+a\s+desempe[nñ]ar|\s+actual)?|oficio|ocupaci[oó]n|puesto)\s*[:\-]\s*([^\n]+?)(?=\s*[\-–]\s*Descripci[oó]n\s+del\b|\s{2,}|\t|\r|\n|$)",
        ],
        "Peso_Kg": [
            r"\b(?:peso(?:\s+corporal)?)\s*[:\-]?\s*(\d{2,3}(?:[\.,]\d{1,2})?)\s*(?:kg|kilos?)?",
        ],
        "Talla_M": [
            r"\b(?:talla|estatura|altura)\s*[:\-]?\s*(\d(?:[\.,]\d{2})|\d{2,3}(?:[\.,]\d{1,2})?)\s*(?:cm|m|mts?)?",
        ],
        "IMC": [
            r"\b(?:i\.?m\.?c\.?|[ií]ndice\s+de\s+masa\s+corporal)\s*[:\-]?\s*(\d{1,2}(?:[\.,]\d{1,2})?)",
        ],
        "Clasificacion_IMC": [
            rf"(?:clasificaci[oó]n\s+imc|interpretaci[oó]n(?:\s+imc)?|estado\s+nutricional)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Actividad_Fisica": [
            rf"(?:actividad\s+f[ií]sica|ejercicio|deporte|sedentarismo)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Alcohol": [
            r"(?:alcohol|licor|bebidas\s+alcoh[oó]licas|etilismo)\s*[:\-]\s*([^\n]+?)(?=\s*[\-–]?\s*¿?\s*Ha\s+tenido\s+problemas\s+con\s+la\s+bebida\s*\??\s*:?|\s{2,}|\t|\r|\n|$)",
        ],
        "Fuma": [
            rf"(?:tipo\s+de\s+fumador|cigarrillo|fuma|tabaquismo|fumador)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Accidentes_Trabajo": [
            rf"(?:accidentes?\s+de\s+trabajo|accidente\s+laboral)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Enfermedades": [
            rf"(?:enfermedad(?:es)?\s+laboral(?:es)?|enfermedades)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Recomendaciones": [
            r"(?:recomendaciones(?:\s+m[eé]dicas|\s+laborales|\s+generales)?|conducta|sugerencias)\s*[:\-]\s*([^\n]+)",
        ],
        "Tension_Arterial": [
            r"(?:tensi[oó]n(?:\s+arterial)?|presi[oó]n\s+arterial|t\.?a\.?|p\.?a\.?)\s*[:\-]?\s*(\d{2,3}\s*/\s*\d{2,3})",
            r"\b(\d{2,3}\s*/\s*\d{2,3})\s*mm\s*hg\b",
        ],
        "Frec_Cardiaca": [
            r"(?:frec(?:uencia)?\.?\s*card[ií]aca|f\.?c\.?|pulso)\s*[:\-]?\s*(\d{2,3})\s*(?:lpm|x\s*min|lat)?",
        ],
        "Empresa": [
            rf"(?:empresa|raz[oó]n\s+social|compa[nñ][ií]a|empleador|cliente|entidad)\s*[:\-]\s*([^\n]+?){_NEXT_FIELD_STOP}",
        ],
        "Estrato": [
            r"\b(?:estrato(?:\s+socioecon[oó]mico)?)\s*[:\-]?\s*([1-6])\b",
        ],
    }

    extraidos: dict[str, str] = {}
    for col in CAMPOS_EXTRACCION:
        extraidos[col] = _match_first(texto, sinonimos.get(col, []))

    if not _tiene_identificacion_valida(extraidos["Identificacion"]):
        return {col: "" for col in CAMPOS_EXTRACCION}

    cie10_sec, diag_sec = _extraer_impresion_diagnostica(texto)
    extraidos["CIE10_Principal"] = cie10_sec or _match_first(
        texto,
        [
            r"(?:cie[\-\s]?10|c[oó]digo\s+diagn[oó]stico)\s*[:\-]?\s*(?:cie[\-\s]?10\s*[:\-]?\s*)?([A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?)\b",
            r"(?<!CIE)(?<!CIE-)(?<!CIE\s)\b([A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?)\b",
        ],
    )
    extraidos["Diagnostico_Principal"] = diag_sec or _match_first(
        texto,
        [
            r"(?:diagn[oó]stico(?:\s+principal|\s+1\s*\(m[eé]dico\))?|impresi[oó]n\s+diagn[oó]stica|dx\s+principal|hallazgos?\s+cl[ií]nicos?)\s*[:\-]\s*(?:(?:CIE[\-\s]?10\s*[:\-]?\s*)?[A-TV-Z]\d{2}(?:\.?\d[A-Z0-9]?)?\s*[\-–:]?\s*)?([^\n]+)",
        ],
    )

    extraidos["Concepto_Aptitud"] = _extraer_concepto_aptitud_raw(texto)
    extraidos.update(_detectar_examenes_estricto(texto))
    extraidos["Osteomuscular"] = _detectar_osteomuscular(texto)

    return _normalizar_datos_derivados(extraidos)


def procesar_historia_clinica(
    fuente: PdfSource,
    archivo: str = "historia_clinica.pdf",
    encabezados_sabana: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Procesa un PDF en memoria aplicando Capa 1 (SIMEDI), respaldo Capa 2 y OCR liviano para Sexo."""
    texto = _extraer_texto_pdf(fuente)
    datos_simedi = extraer_simedi(texto)

    if datos_simedi is not None:
        capa = "capa_1_simedi"
        datos = datos_simedi
    else:
        capa = "capa_2_generico"
        datos = extraer_generico(texto)

    # OCR liviano únicamente en el recorte superior de página 1 si Sexo vino vacío en texto plano
    if _tiene_identificacion_valida(datos.get("Identificacion", "")) and not datos.get("Sexo"):
        sexo_ocr = _extraer_sexo_ocr_pagina1(fuente)
        if sexo_ocr:
            datos["Sexo"] = sexo_ocr

    fila_tsv = _construir_fila_tsv_157(datos, encabezados_sabana=encabezados_sabana)
    return {
        "archivo": limpiar_celda(archivo) or "historia_clinica.pdf",
        "capa": capa,
        "datos": datos,
        "fila_tsv": fila_tsv,
    }


def procesar_lote(
    archivos: list[tuple[str, PdfSource]],
    encabezados_sabana: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Procesa un lote de PDFs y retorna filas individuales + bloque TSV consolidado (157 col.)."""
    columnas_salida = (
        list(encabezados_sabana)
        if encabezados_sabana and len(encabezados_sabana) >= TOTAL_COLUMNAS_SABANA
        else list(COLUMNAS_SABANA)
    )

    resultados: list[dict[str, Any]] = []
    for nombre_archivo, fuente in archivos:
        resultados.append(
            procesar_historia_clinica(
                fuente=fuente,
                archivo=nombre_archivo,
                encabezados_sabana=columnas_salida,
            )
        )

    encabezado_tsv = "\t".join(limpiar_celda(c) for c in columnas_salida)
    bloque_tsv = "\n".join(item["fila_tsv"] for item in resultados)
    total_capa_1 = sum(1 for item in resultados if item["capa"] == "capa_1_simedi")
    total_capa_2 = sum(1 for item in resultados if item["capa"] == "capa_2_generico")

    return {
        "columnas": columnas_salida,
        "campos_extraidos": list(CAMPOS_EXTRACCION),
        "total_columnas_sabana": len(columnas_salida),
        "encabezado_tsv": encabezado_tsv,
        "resultados": resultados,
        "bloque_tsv": bloque_tsv,
        "total_archivos": len(resultados),
        "total_capa_1": total_capa_1,
        "total_capa_2": total_capa_2,
    }
