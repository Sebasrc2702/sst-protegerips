"""Motor de Profesiogramas (Fases 1 a 4) 100 % en memoria para sst-protegerips.

Incluye:
1. Carga multiarchivo acumulativa `.xlsx`, `.xlsm`, `.pdf` y `.docx` con clasificación
   automática de archivos (`Profesiograma`, `IPER / GTC 45`, `Perfil de cargo`, `Vacunación`,
   `Otro soporte`), extracción de metadata en celdas combinadas y mapeo de pestañas.
2. Parser heurístico y tolerante para matrices Excel variables:
   - Celdas combinadas bajo `CARGO` con consecutivos numéricos (`1, 2, 3...`) -> columna contigua.
   - Encabezados multinivel (2 filas, ej. `Manipulación de alimentos` -> `FF`, `KOH`, `COP`).
   - Marcas de aplicabilidad flexibles (`X`, `SI`, `1`, `2`, `3`, `A`, `B`, `ANUAL`, `BIENAL`, `•`, `✓`)
     apoyadas en la hoja `NOMENCLATURA`.
3. Motor de auditoría y conciliación:
   - Cargos omitidos entre hojas y contra IPER / Perfiles de cargo.
   - Discrepancias fuertes y posibles filas invertidas entre `INGRESO` y `PERIÓDICO`.
   - Umbrales de post-incapacidad desactualizados en `EXTRAORDINARIOS` (ej. `15 días` vs `>= 30 días` Res. 1843/2025).
   - Normativa desactualizada (Res. 1409/2012 -> Res. 4272/2021, Res. 2346/2007 -> Res. 1843/2025, etc.).
4. Agrupación GES ("Agrupar"), matriz determinista de 15 columnas, exportación TSV limpia y
   paquete compacto para skill Gemini (sin API key ni persistencia de archivos/datos crudos).
"""

from __future__ import annotations

import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from typing import Any, Optional

import openpyxl
import pandas as pd
import pdfplumber

COLUMNAS_MATRIZ_15: tuple[str, ...] = (
    "Cargo",
    "Peligro / Riesgo",
    "Actividad / Exposición",
    "Efecto / Alteración",
    "Objetivo del Examen",
    "Examen / Paraclínico",
    "Ingreso",
    "Periódico",
    "Egreso",
    "Post-Incapacidad",
    "Periodicidad / Criterio",
    "Marco Normativo",
    "Justificación Técnica / Médica",
    "Proyección Probabilística",
    "Observación / Dictamen",
)

# Reglas de mapeo de pestañas de Excel
_TAB_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("PRESENTACION", re.compile(r"(?:PRESENTACI[OÓ]N|PORTADA|CAR[AÁ]TULA|CONTROL\s+DE\s+CAMBIOS)", re.IGNORECASE)),
    ("EXTRAORDINARIOS", re.compile(r"(?:EXTRAORDINARI|POST[\-\s]?INCAPACIDAD|REINTEGRO|REUBICACI[OÓ]N)", re.IGNORECASE)),
    ("INGRESO", re.compile(r"(?:PRE[\-\s]?INGRESO|INGRESO|ADMISI[OÓ]N)", re.IGNORECASE)),
    ("PERIODICO", re.compile(r"(?:PERI[OÓ]DIC|SEGUIMIENTO|ANUAL)", re.IGNORECASE)),
    ("EGRESO", re.compile(r"(?:EGRESO|RETIRO)", re.IGNORECASE)),
    ("NOMENCLATURA", re.compile(r"(?:NOMENCLATURA|CONVENCION|LEYENDA|GLOSARIO)", re.IGNORECASE)),
    ("BIOFISICOS", re.compile(r"(?:BIOF[IÍ]SIC|ALTURAS|CONFINAD|PARACL[IÍ]NIC|OSTEOMUSCULAR)", re.IGNORECASE)),
    ("VACUNAS", re.compile(r"(?:VACUNA|INMUNIZACI[OÓ]N|BIOL[OÓ]GIC)", re.IGNORECASE)),
    ("IPER", re.compile(r"(?:IPER|IPVR|GTC[\s\-]?45|PELIGRO|RIESGO)", re.IGNORECASE)),
)

# Normativa desactualizada a auditar
_OUTDATED_NORMS: tuple[tuple[re.Pattern[str], str, str, str], ...] = (
    (
        re.compile(r"\b(?:Res(?:oluci[oó]n)?\.?\s*)?1409\s*(?:de\s*|/\s*)?2012\b", re.IGNORECASE),
        "Resolución 1409 de 2012",
        "Resolución 4272 de 2021 (Trabajo en Alturas)",
        "alta",
    ),
    (
        re.compile(r"\b(?:Res(?:oluci[oó]n)?\.?\s*)?2346\s*(?:de\s*|/\s*)?2007\b", re.IGNORECASE),
        "Resolución 2346 de 2007",
        "Resolución 1843 de 2025 (Evaluaciones Médicas Ocupacionales)",
        "alta",
    ),
    (
        re.compile(r"\b(?:Res(?:oluci[oó]n)?\.?\s*)?1111\s*(?:de\s*|/\s*)?2017\b", re.IGNORECASE),
        "Resolución 1111 de 2017",
        "Resolución 0312 de 2019 (Estándares Mínimos SG-SST)",
        "media",
    ),
    (
        re.compile(r"\b(?:Dec(?:reto)?\.?\s*)?1443\s*(?:de\s*|/\s*)?2014\b", re.IGNORECASE),
        "Decreto 1443 de 2014",
        "Decreto 1072 de 2015 (DUR Sector Trabajo)",
        "media",
    ),
)

# Umbral de post-incapacidad desactualizado (< 30 días, ej. 15 días vs >= 30 días Res. 1843/2025)
_POST_INCAPACIDAD_THRESHOLD_RE = re.compile(
    r"(?:(?:post[\-\s]?incapacidad|incapacidad(?:es)?|reintegro)[^\n]{0,80}?(?:>|>=|mayor(?:es)?\s+(?:a|o\s+igual\s+a)|superior(?:es)?\s+a|de)?\s*(\d{1,2})\s*d[ií]as|"
    r"(?:>|>=|mayor(?:es)?\s+(?:a|o\s+igual\s+a)|superior(?:es)?\s+a)\s*(\d{1,2})\s*d[ií]as[^\n]{0,60}?(?:incapacidad|reintegro))",
    re.IGNORECASE,
)

# Diccionario de sinónimos de exámenes -> nombre canónico normalizado
_EXAM_SYNONYMS: tuple[tuple[str, list[str]], ...] = (
    (
        "Evaluación Médica Ocupacional",
        [
            r"\bEMO\b",
            r"EVALUACI[OÓ]N\s+M[EÉ]DICA\s+OCUPACIONAL",
            r"EXAMEN\s+M[EÉ]DICO\s+OCUPACIONAL",
            r"C\.?\s*M[EÉ]DICO\s+OCUPACIONAL",
            r"MEDICINA\s+OCUPACIONAL",
            r"VALORACI[OÓ]N\s+M[EÉ]DICA\s+OCUPACIONAL",
        ],
    ),
    (
        "Énfasis Osteomuscular",
        [
            r"[EÉ]NFASIS\s+OSTEOMUSCULAR",
            r"ANEXO\s+OSTEOMUSCULAR",
            r"A\.?\s*OSTEOMUSCULAR",
            r"EVALUACI[OÓ]N\s+OSTEOMUSCULAR",
            r"OSTEOMUSCULAR",
        ],
    ),
    (
        "Audiometría",
        [r"AUDIOMETR[IÍ]A(?:\s+TONAL|\s+CL[IÍ]NICA|\s+TAMIZ|\s+OCUPACIONAL)?"],
    ),
    (
        "Optometría",
        [r"OPTOMETR[IÍ]A(?:\s+OCUPACIONAL|\s+CL[IÍ]NICA)?"],
    ),
    (
        "Visiometría",
        [r"VISIOMETR[IÍ]A(?:\s+OCUPACIONAL)?"],
    ),
    (
        "Espirometría",
        [r"ESPIROMETR[IÍ]A(?:\s+FORZADA|\s+OCUPACIONAL)?"],
    ),
    (
        "Electrocardiograma",
        [r"ELECTROCARDIOGRAMA", r"\bEKG\b", r"\bECG\b", r"\bELECTRO\b"],
    ),
    (
        "Énfasis Trabajo en Alturas",
        [
            r"TRABAJO\s+EN\s+ALTURAS",
            r"ANEXO\s+ALTURAS",
            r"[EÉ]NFASIS\s+ALTURAS",
            r"A\.?\s*ALTURAS",
            r"\bALTURAS\b",
        ],
    ),
    (
        "Énfasis Espacios Confinados",
        [
            r"ESPACIOS\s+CONFINADOS",
            r"ANEXO\s+CONFINADOS",
            r"[EÉ]NFASIS\s+CONFINADOS",
            r"\bCONFINADOS\b",
        ],
    ),
    (
        "Énfasis Cardiovascular",
        [
            r"[EÉ]NFASIS\s+CARDIOVASCULAR",
            r"ANEXO\s+CARDIOVASCULAR",
            r"A\.?\s*CARDIOVASCULAR",
            r"EVALUACI[OÓ]N\s+CARDIOVASCULAR",
        ],
    ),
    (
        "Glicemia",
        [r"GLICEMIA(?:\s+BASAL|\s+EN\s+AYUNAS)?", r"GLUCOSA"],
    ),
    (
        "Perfil Lipídico",
        [r"PERFIL\s+LIP[IÍ]DICO", r"COLESTEROL(?:\s+Y\s+TRIGLIC[EÉ]RIDOS)?"],
    ),
    (
        "Hemograma",
        [r"HEMOGRAMA", r"CUADRO\s+HEM[AÁ]TICO", r"\bCH\b"],
    ),
    (
        "Prueba Psicosensométrica",
        [r"PSICOSENSOM[EÉ]TRIC[OA]", r"MANEJO\s+DEFENSIVO", r"CONDUCCI[OÓ]N"],
    ),
    (
        "Frotis Faríngeo (FF)",
        [r"FROTIS\s+FAR[IÍ]NGEO", r"\bFF\b"],
    ),
    (
        "KOH (Manipulación de Alimentos)",
        [r"\bKOH\b"],
    ),
    (
        "Coprológico (COP)",
        [r"COPROL[OÓ]GICO", r"\bCOP\b"],
    ),
    (
        "Manipulación de Alimentos",
        [r"MANIPULACI[OÓ]N\s+DE\s+ALIMENTOS"],
    ),
    (
        "Vacunación (Tétanos / Hepatitis B)",
        [r"VACUNA(?:CI[OÓ]N)?(?:\s+T[EÉ]TANOS|\s+HEPATITIS|\s+FIEBRE\s+AMARILLA)?", r"T[EÉ]TANOS", r"HEPATITIS\s+B"],
    ),
)

_EXAM_METADATA: dict[str, dict[str, str]] = {
    "Evaluación Médica Ocupacional": {
        "peligro": "Condiciones generales de trabajo y exposición ocupacional",
        "actividad": "Desempeño habitual de funciones del cargo",
        "efecto": "Alteraciones sistémicas o agravamiento de condiciones preexistentes",
        "objetivo": "Determinar aptitud médico-laboral y vigilancia de condiciones de salud",
        "egreso": "SI",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días",
        "marco": "Decreto 1072/2015, Res. 0312/2019, Res. 1843/2025",
        "justificacion": "Evaluación integral obligatoria de ingreso, seguimiento periódico, reintegro (>= 30 días) y egreso.",
    },
    "Énfasis Osteomuscular": {
        "peligro": "Biomecánico (posturas prolongadas, movimientos repetitivos, manipulación de cargas)",
        "actividad": "Manipulación manual de cargas, trabajo en postura mantenida o repetitiva",
        "efecto": "Desórdenes musculoesqueléticos (lumbalgias, tendinitis, síndrome de túnel carpiano)",
        "objetivo": "Detectar alteraciones osteomusculares tempranas y definir restricciones biomecánicas",
        "egreso": "SI",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días",
        "marco": "Decreto 1072/2015, Res. 1843/2025, GATISO DME",
        "justificacion": "Tamizaje clínico dirigido a columna y extremidades en cargos con carga física o postura prolongada.",
    },
    "Audiometría": {
        "peligro": "Físico (ruido ocupacional continuo o de impacto)",
        "actividad": "Exposición a niveles de presión sonora >= 80 dBA",
        "efecto": "Hipoacusia neurosensorial inducida por ruido (HNIR)",
        "objetivo": "Establecer línea base auditiva y detectar cambios temporales o permanentes de umbral",
        "egreso": "SI",
        "post_incapacidad": "SI",
        "periodicidad": "Anual (o semestral según SVE Ruido)",
        "marco": "Res. 1843/2025, GATISO HNIR, Res. 1792/1990",
        "justificacion": "Vigilancia audiológica para prevención de pérdida auditiva de origen laboral.",
    },
    "Optometría": {
        "peligro": "Físico / Visual (iluminación, videoterminales, precisión visual, conducción)",
        "actividad": "Trabajo prolongado en pantallas, inspección visual o operación de equipos",
        "efecto": "Fatiga visual, defectos refractivos no corregidos, disminución de agudeza visual",
        "objetivo": "Evaluar agudeza visual lejana/cercana, refracción y visión cromática",
        "egreso": "SI",
        "post_incapacidad": "NO",
        "periodicidad": "Anual o bienal según exposición visual",
        "marco": "Decreto 1072/2015, Res. 1843/2025",
        "justificacion": "Asegura capacidad visual compatible con exigencias operativas y seguridad en la tarea.",
    },
    "Visiometría": {
        "peligro": "Visual (videoterminales, lectura técnica, conducción)",
        "actividad": "Labores administrativas u operativas con demanda visual",
        "efecto": "Astenopía y defectos refractivos no detectados",
        "objetivo": "Tamizaje rápido de agudeza visual, forias y percepción cromática",
        "egreso": "SI",
        "post_incapacidad": "NO",
        "periodicidad": "Anual o bienal según riesgo",
        "marco": "Decreto 1072/2015, Res. 1843/2025",
        "justificacion": "Prueba tamiz para identificar necesidad de valoración optométrica correctiva.",
    },
    "Espirometría": {
        "peligro": "Químico (material particulado, polvos, humos, vapores o gases)",
        "actividad": "Exposición respiratoria a agentes químicos o material particulado",
        "efecto": "Alteraciones ventilatorias obstructivas o restrictivas, neumoconiosis, asma laboral",
        "objetivo": "Evaluar función pulmonar basal y detectar deterioro respiratorio precoz",
        "egreso": "SI",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días respiratoria",
        "marco": "Res. 1843/2025, GATISO Neumoconiosis y Asma Ocupacional",
        "justificacion": "Monitoreo funcional respiratorio en cargos con exposición a contaminantes inhalables.",
    },
    "Electrocardiograma": {
        "peligro": "Condiciones de seguridad (alturas, confinados, esfuerzo físico intenso)",
        "actividad": "Tareas críticas de alto riesgo o mayores de 40 años en tarea crítica",
        "efecto": "Arritmias, isquemia silente o síncope durante tarea crítica",
        "objetivo": "Descartar alteraciones del ritmo y conducción cardíaca de riesgo súbito",
        "egreso": "NO",
        "post_incapacidad": "SI",
        "periodicidad": "Anual (tareas críticas) / Post-incapacidad >= 30 días",
        "marco": "Res. 4272/2021, Res. 0491/2020, Res. 1843/2025",
        "justificacion": "Control cardiovascular preventivo para trabajos en alturas, confinados o alta demanda física.",
    },
    "Énfasis Trabajo en Alturas": {
        "peligro": "Condiciones de seguridad (trabajo en alturas >= 2.0 m)",
        "actividad": "Ascenso, permanencia o desplazamiento con riesgo de caída de altura",
        "efecto": "Vértigo, alteración del equilibrio, caída de altura con trauma severo",
        "objetivo": "Verificar aptitud neurológica, vestibular, metabólica y cardiovascular para alturas",
        "egreso": "NO",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días",
        "marco": "Resolución 4272 de 2021, Res. 1843/2025",
        "justificacion": "Exigencia legal vigente para certificación médica de aptitud en trabajo en alturas.",
    },
    "Énfasis Espacios Confinados": {
        "peligro": "Condiciones de seguridad (espacios confinados, atmósferas peligrosas)",
        "actividad": "Ingreso y permanencia en recintos con acceso restringido o ventilación limitada",
        "efecto": "Asfixia, claustrofobia, intoxicación o descompensación cardiorrespiratoria",
        "objetivo": "Confirmar integridad cardiopulmonar, neurológica y psicológica para confinados",
        "egreso": "NO",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días",
        "marco": "Resolución 0491 de 2020, Res. 1843/2025",
        "justificacion": "Validación médica específica exigida para trabajos en espacios confinados.",
    },
    "Énfasis Cardiovascular": {
        "peligro": "Físico / Condiciones de seguridad (alta carga metabólica o tarea crítica)",
        "actividad": "Actividades con demanda cardiovascular sostenida o conducción",
        "efecto": "Descompensación hipertensiva o evento cardiovascular agudo en labor",
        "objetivo": "Estratificar riesgo cardiovascular y controlar factores modificables",
        "egreso": "NO",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días",
        "marco": "Decreto 1072/2015, Res. 1843/2025",
        "justificacion": "Prevención de eventos cardiovasculares en cargos con exigencia física o tareas críticas.",
    },
    "Glicemia": {
        "peligro": "Condiciones de seguridad (alturas, confinados, conducción)",
        "actividad": "Tareas de alto riesgo donde una hipoglicemia compromete la seguridad",
        "efecto": "Hipoglicemia, mareo, pérdida súbita de conciencia",
        "objetivo": "Tamizaje metabólico de alteraciones glicémicas no controladas",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Anual en tareas críticas",
        "marco": "Res. 4272/2021, Res. 0491/2020, Res. 1843/2025",
        "justificacion": "Requisito paraclínico de apoyo para descartar descompensación metabólica en tarea crítica.",
    },
    "Perfil Lipídico": {
        "peligro": "Riesgo cardiovascular asociado a tareas críticas o sedentarismo",
        "actividad": "Trabajo en alturas, conducción o vigilancia cardiovascular",
        "efecto": "Dislipidemia y aumento del riesgo cardiovascular",
        "objetivo": "Identificar dislipidemias para intervención preventiva temprana",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Anual en tareas críticas",
        "marco": "Res. 4272/2021, Res. 1843/2025",
        "justificacion": "Soporte de valoración cardiovascular en perfiles de riesgo crítico.",
    },
    "Hemograma": {
        "peligro": "Químico / Biológico / Tareas críticas",
        "actividad": "Exposición a agentes hematotóxicos o valoración integral basal",
        "efecto": "Anemia, alteraciones hematológicas secundarias a exposición",
        "objetivo": "Evaluar serie roja, blanca y plaquetaria como línea base y seguimiento",
        "egreso": "SI",
        "post_incapacidad": "NO",
        "periodicidad": "Anual según exposición química/biológica",
        "marco": "Decreto 1072/2015, Res. 1843/2025",
        "justificacion": "Paraclínico de tamizaje hematológico en cargos expuestos o tareas críticas.",
    },
    "Prueba Psicosensométrica": {
        "peligro": "Seguridad vial (conducción de vehículos o operación de maquinaria móvil)",
        "actividad": "Operación de vehículos de carga, transporte o montacargas",
        "efecto": "Accidentes de tránsito por déficit de coordinación, tiempos de reacción o atención",
        "objetivo": "Evaluar coordinación visomotora, reflejos y aptitud sensomotriz para conducción",
        "egreso": "NO",
        "post_incapacidad": "SI",
        "periodicidad": "Anual / Post-incapacidad >= 30 días neurológica",
        "marco": "Res. 40595/2022 (PESV), Res. 1843/2025",
        "justificacion": "Garantiza condiciones sensomotrices seguras para conductores y operadores de maquinaria.",
    },
    "Frotis Faríngeo (FF)": {
        "peligro": "Biológico (manipulación directa de alimentos y bebidas)",
        "actividad": "Preparación, servido o empaque de alimentos",
        "efecto": "Transmisión de patógenos respiratorios en alimentos (ETA)",
        "objetivo": "Descartar portación faríngea transmisible en manipuladores",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Anual",
        "marco": "Resolución 2674 de 2013, Res. 1843/2025",
        "justificacion": "Paraclínico sanitario exigido en manipulación de alimentos.",
    },
    "KOH (Manipulación de Alimentos)": {
        "peligro": "Biológico (manipulación directa de alimentos y bebidas)",
        "actividad": "Manipulación de alimentos y superficies",
        "efecto": "Micosis ungueal o cutánea con riesgo de contaminación",
        "objetivo": "Descartar dermatomicosis u onicomicosis en manipuladores",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Anual",
        "marco": "Resolución 2674 de 2013, Res. 1843/2025",
        "justificacion": "Prueba micológica directa exigida en manipulación de alimentos.",
    },
    "Coprológico (COP)": {
        "peligro": "Biológico (manipulación directa de alimentos y bebidas)",
        "actividad": "Manipulación de alimentos y bebidas",
        "efecto": "Transmisión entérica de parásitos (ETA)",
        "objetivo": "Descartar parasitismo intestinal en manipuladores",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Anual",
        "marco": "Resolución 2674 de 2013, Res. 1843/2025",
        "justificacion": "Tamizaje parasitológico sanitario para manipuladores de alimentos.",
    },
    "Vacunación (Tétanos / Hepatitis B)": {
        "peligro": "Biológico (exposición a fluidos, heridas contaminadas o riesgo biológico)",
        "actividad": "Atención asistencial, aseo, mantenimiento o manejo de residuos",
        "efecto": "Infecciones inmunoprevenibles de origen laboral",
        "objetivo": "Verificar esquema de inmunización vigente y proteger contra riesgo biológico",
        "egreso": "NO",
        "post_incapacidad": "NO",
        "periodicidad": "Según esquema vigente y refuerzos",
        "marco": "Decreto 1072/2015, Res. 1843/2025, PAI Colombia",
        "justificacion": "Medida de prevención primaria obligatoria frente a exposición biológica.",
    },
}

_ADMIN_CARGO_RE = re.compile(
    r"\b(?:AUXILIAR\s+ADMINISTRATIV\w*|AUXILIAR\s+DE\s+CAJA|CONTADOR\w*|CONTABILIDAD|SECRETARI\w*|"
    r"RECEPCION\w*|GERENTE|DIRECTOR\w*|COORDINADOR\w*\s+DE\s+VENTAS|ANALISTA\s+FINANCIER\w*|"
    r"TESORER\w*|RECURSOS\s+HUMANOS|TALENTO\s+HUMANO|ABOGAD\w*|ASISTENTE\s+ADMINISTRATIV\w*)",
    re.IGNORECASE,
)

_HIGH_RISK_EXAMS = {
    "Énfasis Trabajo en Alturas",
    "Énfasis Espacios Confinados",
    "Espirometría",
    "Prueba Psicosensométrica",
}

_BASE_POSITIVE_MARKERS = {
    "X", "SI", "SÍ", "1", "2", "3", "A", "B", "C", "P", "I", "E", "R",
    "TRUE", "APLICA", "OK", "S", "YES", "ANUAL", "BIENAL", "BIANUAL",
    "SEMESTRAL", "TRIMESTRAL", "MENSUAL", "CADA 2 ANOS", "CADA ANO",
    "•", "●", "✓", "✔", "√",
}

_NEGATIVE_MARKERS = {"", "NO", "N/A", "NA", "0", "-", "—", "NO APLICA", "NINGUNO", "NINGUNA", "FALSE"}

_CARGO_COL_CANDIDATES = (
    "cargo",
    "nombre_cargo",
    "nombre_del_cargo",
    "puesto",
    "puesto_de_trabajo",
    "ocupacion",
    "perfil",
    "perfil_del_cargo",
    "cargos",
)

_EXAM_LIST_COL_CANDIDATES = (
    "examen",
    "examenes",
    "examenes_practicados",
    "examen_paraclinico",
    "paraclinicos",
    "bateria",
    "evaluaciones",
    "pruebas",
)

_NON_CARGO_STOPWORDS = {
    "cargo", "cargos", "puesto", "perfil", "total", "subtotal", "convenciones",
    "observaciones", "nomenclatura", "elaboro", "reviso", "aprobo", "firma",
    "fecha", "item", "no", "nro", "numero", "codigo", "nombre", "nombre_del_cargo",
}


def obtener_estado_profesiogramas() -> dict[str, Any]:
    """Retorna el estado operativo del módulo de Profesiogramas (Fases 1 a 4)."""
    return {
        "modulo": "Profesiogramas",
        "estado": "activo",
        "mensaje": "Módulo Profesiogramas operativo (Fases 1 a 4 en memoria)",
        "alcance": [
            "Carga acumulativa multiarchivo (.xlsx, .xlsm, .pdf, .docx) en memoria con clasificación automática y mapeo de pestañas.",
            "Parser heurístico para encabezados combinados, multinivel y convenciones de NOMENCLATURA.",
            "Auditoría de cargos omitidos, filas invertidas entre INGRESO y PERIÓDICO, umbrales de post-incapacidad (15 vs >= 30 días) y normativa desactualizada.",
            "Agrupación GES y matriz determinista TSV de 15 columnas + paquete para skill Gemini.",
        ],
    }


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _norm_key(text: str) -> str:
    plain = _strip_accents(text).strip().lower()
    return "_".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    try:
        if pd.isna(val):
            return ""
    except (TypeError, ValueError):
        pass
    txt = str(val).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return re.sub(r"\s+", " ", txt).strip()


def _classify_sheet_name(sheet_name: str) -> str:
    for canonical, pattern in _TAB_PATTERNS:
        if pattern.search(sheet_name):
            return canonical
    return "OTRA"


def _classify_file_type(filename: str, text_sample: str = "", sheet_cats: Optional[set[str]] = None) -> str:
    """Clasifica automáticamente cada archivo subido en su rol dentro del lote."""
    lower = _strip_accents(filename).lower()
    sample = _strip_accents(text_sample[:2500]).upper()
    cats = sheet_cats or set()

    if any(k in lower for k in ("profesiograma", "ft-sst", "matriz_medica")) or (
        {"INGRESO", "PERIODICO"} & cats
    ):
        return "Profesiograma"
    if any(k in lower for k in ("iper", "ipvr", "gtc45", "gtc_45", "gtc-45", "peligro", "riesgo")) or (
        "IPER" in cats or re.search(r"\b(?:GTC\s*45|IPER|IPVR|MATRIZ\s+DE\s+PELIGROS)\b", sample)
    ):
        return "IPER / GTC 45"
    if lower.endswith(".docx") or any(k in lower for k in ("perfil", "manual_funciones", "descripcion_cargo")) or (
        re.search(r"\b(?:PERFIL\s+DEL?\s+CARGO|MANUAL\s+DE\s+FUNCIONES|DESCRIPCION\s+DEL\s+CARGO)\b", sample)
    ):
        return "Perfil de cargo"
    if any(k in lower for k in ("vacuna", "inmuniz", "biolog")) or (
        "VACUNAS" in cats or re.search(r"\b(?:ESQUEMA\s+DE\s+VACUNACION|VACUNACION)\b", sample)
    ):
        return "Vacunación"
    return "Otro soporte"


def normalizar_examen(raw_exam: str) -> str:
    """Normaliza el nombre de un examen usando el diccionario de sinónimos."""
    limpio = _clean_cell(raw_exam)
    if not limpio:
        return ""
    plain = _strip_accents(limpio).upper()
    for canonico, patrones in _EXAM_SYNONYMS:
        if any(re.search(pat, plain, re.IGNORECASE) for pat in patrones):
            return canonico
    return limpio


def separar_items_clinicos(raw_value: str) -> list[str]:
    """Separa ítems clínicos compuestos en filas independientes y los normaliza."""
    limpio = _clean_cell(raw_value)
    if not limpio:
        return []
    partes = re.split(r"[,;/+|\n]+|\s+\+\s+", limpio)
    resultado: list[str] = []
    vistos: set[str] = set()
    for parte in partes:
        item = normalizar_examen(parte)
        if item and len(item) >= 2 and item not in vistos:
            vistos.add(item)
            resultado.append(item)
    return resultado


def _extract_metadata_from_grid(rows_data: list[list[Any]], metadata: dict[str, Optional[str]]) -> None:
    """Extrae NIT, Empresa/Razón Social, CIIU y Nivel de riesgo incluso en celdas combinadas (B9 -> E9)."""
    for row in rows_data[:65]:
        cleaned = [_clean_cell(v) for v in row]
        for idx, cell in enumerate(cleaned):
            if not cell:
                continue
            plain = _strip_accents(cell).upper().strip(" :.-")

            def _next_non_empty(start_col: int) -> str:
                for nxt in cleaned[start_col + 1 : start_col + 10]:
                    if nxt:
                        return nxt
                return ""

            # NIT
            if not metadata.get("nit"):
                if re.match(r"^NIT$", plain) or plain.startswith("NIT "):
                    inline = re.search(
                        r"([0-9]{6,12}(?:[\.\-][0-9kK])?(?:[\.\-][0-9]{1,3})*)",
                        cell,
                    )
                    candidate = inline.group(1) if inline else _next_non_empty(idx)
                    if candidate:
                        m_nit = re.search(
                            r"([0-9]{2,3}(?:\.[0-9]{3}){2}(?:-[0-9kK])?|[0-9]{6,12}(?:-[0-9kK])?)",
                            candidate,
                        )
                        if m_nit:
                            metadata["nit"] = m_nit.group(1)

            # Empresa / Razón social
            if not metadata.get("razon_social"):
                if plain in {"EMPRESA", "RAZON SOCIAL", "NOMBRE DE LA EMPRESA", "CLIENTE", "EMPLEADOR"}:
                    val = _next_non_empty(idx)
                    if val and len(val) >= 3 and not re.match(r"^(?:NIT|CIIU|FECHA)\b", _strip_accents(val).upper()):
                        metadata["razon_social"] = val

            # CIIU
            if not metadata.get("ciiu"):
                if plain in {"CIIU", "CODIGO CIIU", "ACTIVIDAD ECONOMICA CIIU"}:
                    val = _next_non_empty(idx)
                    m_ciiu = re.search(r"\b(\d{4})\b", val)
                    if m_ciiu:
                        metadata["ciiu"] = m_ciiu.group(1)

            # Nivel de riesgo
            if not metadata.get("nivel_riesgo"):
                if plain in {"NIVEL DE RIESGO", "CLASE DE RIESGO", "RIESGO ARL", "CLASE DE RIESGO ARL"}:
                    val = _next_non_empty(idx)
                    m_r = re.search(r"\b(I{1,3}|IV|V|[1-5])\b", _strip_accents(val).upper())
                    if m_r:
                        metadata["nivel_riesgo"] = m_r.group(1)


def _extract_metadata_from_text(texto: str, metadata: dict[str, Optional[str]]) -> None:
    """Extrae razón social, NIT, CIIU y nivel de riesgo desde texto libre."""
    if not texto:
        return

    if not metadata.get("razon_social"):
        m = re.search(
            r"(?:Raz[oó]n\s+Social|Empresa|Cliente|Empleador)\s*[:\-]\s*([^\n|]{3,120})",
            texto,
            re.IGNORECASE,
        )
        if m:
            val = _clean_cell(m.group(1))
            val = re.split(r"\b(?:NIT|CIIU|Riesgo|Fecha|Sede)\s*[:\-]", val, flags=re.IGNORECASE)[0].strip(" -–:|")
            if len(val) >= 3:
                metadata["razon_social"] = val

    if not metadata.get("nit"):
        m = re.search(
            r"\bNIT\s*[:\-#]?\s*([0-9]{2,3}(?:\.[0-9]{3}){2}(?:-[0-9kK])?|[0-9]{6,12}(?:-[0-9kK])?)",
            texto,
            re.IGNORECASE,
        )
        if m:
            metadata["nit"] = _clean_cell(m.group(1))

    if not metadata.get("ciiu"):
        m = re.search(r"\b(?:C[oó]digo\s+)?CIIU\s*[:\-#]?\s*(\d{4})\b", texto, re.IGNORECASE)
        if m:
            metadata["ciiu"] = m.group(1)

    if not metadata.get("nivel_riesgo"):
        m = re.search(
            r"\b(?:Nivel|Clase)\s+de\s+[Rr]iesgo(?:\s+ARL)?\s*[:\-]?\s*(I{1,3}|IV|V|[1-5])\b",
            texto,
            re.IGNORECASE,
        )
        if m:
            metadata["nivel_riesgo"] = m.group(1).upper()


def _scan_outdated_norms(
    texto: str,
    origen: str,
    categoria_hoja: str,
    hallazgos: list[dict[str, Any]],
    seen: set[str],
) -> None:
    for pattern, norma_vieja, reemplazo, severidad in _OUTDATED_NORMS:
        if pattern.search(texto):
            key = f"norm:{norma_vieja}:{origen}"
            if key not in seen:
                seen.add(key)
                hallazgos.append(
                    {
                        "tipo": "normativa_desactualizada",
                        "severidad": severidad,
                        "origen": origen,
                        "detalle": f"Se cita {norma_vieja}; actualizar a {reemplazo}.",
                    }
                )

    # Auditar umbral de post-incapacidad < 30 días (ej. 15 días en EXTRAORDINARIOS)
    for m in _POST_INCAPACIDAD_THRESHOLD_RE.finditer(texto):
        dias_str = m.group(1) or m.group(2)
        if not dias_str:
            continue
        dias = int(dias_str)
        if 0 < dias < 30:
            key = f"postinc:{dias}:{origen}"
            if key not in seen:
                seen.add(key)
                hallazgos.append(
                    {
                        "tipo": "normativa_desactualizada",
                        "severidad": "alta",
                        "origen": origen,
                        "detalle": (
                            f"Umbral de post-incapacidad desactualizado ({dias} días) en "
                            f"{categoria_hoja or origen}; actualizar a >= 30 días según Resolución 1843 de 2025."
                        ),
                    }
                )


def _extract_nomenclature_codes(rows_data: list[list[Any]]) -> set[str]:
    """Extrae códigos de convención de la hoja `NOMENCLATURA` (ej. 1, 2, 3, A, B, ANUAL)."""
    codes: set[str] = set()
    for row in rows_data[:80]:
        cleaned = [_clean_cell(v) for v in row]
        for idx, cell in enumerate(cleaned):
            token = _strip_accents(cell).upper().strip()
            if not token or token in _NEGATIVE_MARKERS:
                continue
            if re.match(r"^[A-Z0-9]{1,2}$", token) or token in {"ANUAL", "BIENAL", "BIANUAL", "SEMESTRAL"}:
                # Confirmar que tiene descripción a la derecha (no es un encabezado suelto)
                if any(cleaned[idx + 1 : idx + 4]):
                    codes.add(token)
    return codes


def _find_header_row_index(df_raw: pd.DataFrame) -> int:
    limit = min(20, len(df_raw))
    for i in range(limit):
        row_vals = [_norm_key(_clean_cell(v)) for v in df_raw.iloc[i].tolist()]
        if any(v in _CARGO_COL_CANDIDATES for v in row_vals):
            return i
    return 0


def _build_multilevel_headers(
    df_raw: pd.DataFrame,
    header_idx: int,
    cargo_col_idx: int,
) -> tuple[list[str], int]:
    """Soporta encabezados de 1 o 2 filas (ej. `Manipulación de alimentos` -> `FF`, `KOH`, `COP`)."""
    parent_row = [_clean_cell(v) for v in df_raw.iloc[header_idx].tolist()]
    num_cols = len(parent_row)

    # Verificar si la fila siguiente es un subencabezado (fila 2 de headers)
    use_two_rows = False
    sub_row: list[str] = [""] * num_cols
    if header_idx + 1 < len(df_raw):
        sub_row = [_clean_cell(v) for v in df_raw.iloc[header_idx + 1].tolist()]
        cargo_sub = _norm_key(sub_row[cargo_col_idx]) if cargo_col_idx < len(sub_row) else ""
        right_sub = (
            _norm_key(sub_row[cargo_col_idx + 1])
            if cargo_col_idx + 1 < len(sub_row)
            else ""
        )
        non_empty_subs = [
            v for j, v in enumerate(sub_row)
            if j != cargo_col_idx and v and _strip_accents(v).upper() not in _BASE_POSITIVE_MARKERS
        ]
        # Si la celda de cargo en fila+1 está vacía o es sub-etiqueta (#/No./Cargo) y hay sub-encabezados
        if (cargo_sub in {"", "no", "nro", "item", "cargo"} and right_sub in {"", "cargo", "nombre", "nombre_del_cargo"}) and len(non_empty_subs) >= 2:
            use_two_rows = True

    if not use_two_rows:
        headers = [v or f"Col_{j + 1}" for j, v in enumerate(parent_row)]
        return headers, header_idx + 1

    # Forward-fill encabezados padre para columnas combinadas que tienen subencabezado debajo
    filled_parents: list[str] = []
    last_parent = ""
    for j in range(num_cols):
        if parent_row[j]:
            last_parent = parent_row[j]
            filled_parents.append(parent_row[j])
        elif sub_row[j]:
            filled_parents.append(last_parent)
        else:
            filled_parents.append("")

    combined: list[str] = []
    for j in range(num_cols):
        p = filled_parents[j]
        s = sub_row[j]
        if p and s and _norm_key(p) != _norm_key(s):
            combined.append(f"{p} - {s}")
        elif s:
            combined.append(s)
        elif p:
            combined.append(p)
        else:
            combined.append(f"Col_{j + 1}")

    return combined, header_idx + 2


def _resolve_real_cargo_col_index(df_data: pd.DataFrame, initial_idx: int) -> int:
    """Si la columna bajo `CARGO` solo tiene consecutivos numéricos (`1, 2, 3...`), usa la contigua derecha."""
    if initial_idx + 1 >= df_data.shape[1]:
        return initial_idx

    sample_vals = [
        _clean_cell(v)
        for v in df_data.iloc[:30, initial_idx].tolist()
        if _clean_cell(v)
    ]
    if not sample_vals:
        # Si la columna bajo CARGO está completamente vacía, verificar la contigua derecha
        right_vals = [
            _clean_cell(v)
            for v in df_data.iloc[:30, initial_idx + 1].tolist()
            if _clean_cell(v)
        ]
        return initial_idx + 1 if right_vals else initial_idx

    numeric_count = sum(1 for v in sample_vals if re.match(r"^\d+(?:\.0)?$", v))
    if numeric_count / len(sample_vals) >= 0.6:
        return initial_idx + 1

    return initial_idx


def _is_valid_cargo_name(cargo_raw: str) -> bool:
    if not cargo_raw or len(cargo_raw) < 3:
        return False
    if re.match(r"^\d+(?:\.\d+)?$", cargo_raw):
        return False
    if _norm_key(cargo_raw) in _NON_CARGO_STOPWORDS:
        return False
    if re.match(r"^(?:TOTAL|SUBTOTAL|ELABOR[OÓ]|REVIS[OÓ]|APROB[OÓ]|NOTA|CONVENCION)", _strip_accents(cargo_raw).upper()):
        return False
    return True


def _is_applicable_marker(val: str, positive_markers: set[str]) -> bool:
    plain = _strip_accents(val).upper().strip()
    if plain in _NEGATIVE_MARKERS:
        return False
    if plain in positive_markers:
        return True
    if re.match(r"^(?:SI\b|ANUAL|BIENAL|BIANUAL|SEMESTRAL|CADA\s+\d+\s+A[NÑ]O)", plain):
        return True
    return False


def _parse_excel_file(
    filename: str,
    content: bytes,
    metadata: dict[str, Optional[str]],
    pestanas_mapeadas: list[dict[str, str]],
    cargos_por_momento: dict[str, dict[str, set[str]]],
    cargos_soporte: dict[str, set[str]],
    hallazgos: list[dict[str, Any]],
    seen_hallazgos: set[str],
) -> tuple[str, list[str]]:
    """Lee `.xlsx` / `.xlsm` en memoria sin ejecutar macros. Retorna `(tipo_archivo, cargos_detectados)`."""
    try:
        wb = openpyxl.load_workbook(
            io.BytesIO(content),
            data_only=True,
            read_only=True,
        )
    except Exception as exc:
        raise ValueError(f"No se pudo leer el archivo Excel '{filename}'.") from exc

    sheet_rows_cache: dict[str, list[list[Any]]] = {}
    sheet_cats: set[str] = set()
    extra_markers: set[str] = set()
    cargos_archivo: list[str] = []
    cargos_archivo_set: set[str] = set()
    text_sample_parts: list[str] = []

    try:
        for sheet_name in wb.sheetnames:
            categoria = _classify_sheet_name(sheet_name)
            sheet_cats.add(categoria)
            pestanas_mapeadas.append(
                {
                    "archivo": filename,
                    "pestana": sheet_name,
                    "categoria": categoria,
                }
            )
            ws = wb[sheet_name]
            rows_data = [list(r) for r in ws.iter_rows(values_only=True)]
            sheet_rows_cache[sheet_name] = rows_data

            _extract_metadata_from_grid(rows_data, metadata)

            texto_hoja_partes: list[str] = []
            for r in rows_data[:80]:
                linea = " ".join(_clean_cell(v) for v in r if _clean_cell(v))
                if linea:
                    texto_hoja_partes.append(linea)
            texto_hoja = "\n".join(texto_hoja_partes)
            if len(text_sample_parts) < 3 and texto_hoja:
                text_sample_parts.append(texto_hoja[:800])

            _extract_metadata_from_text(texto_hoja, metadata)
            _scan_outdated_norms(
                texto_hoja,
                f"{filename} :: {sheet_name}",
                categoria,
                hallazgos,
                seen_hallazgos,
            )

            if categoria == "NOMENCLATURA":
                extra_markers.update(_extract_nomenclature_codes(rows_data))
    finally:
        wb.close()

    positive_markers = _BASE_POSITIVE_MARKERS | extra_markers
    tipo_archivo = _classify_file_type(filename, "\n".join(text_sample_parts), sheet_cats)

    # Segunda pasada: extraer matrices de cargos/exámenes con convenciones de NOMENCLATURA ya cargadas
    for sheet_name, rows_data in sheet_rows_cache.items():
        if not rows_data:
            continue
        categoria = _classify_sheet_name(sheet_name)
        if categoria in {"PRESENTACION", "NOMENCLATURA", "EXTRAORDINARIOS", "VACUNAS"}:
            continue

        df_raw = pd.DataFrame(rows_data, dtype=object)
        if df_raw.empty:
            continue

        header_idx = _find_header_row_index(df_raw)
        row_keys = [_norm_key(_clean_cell(v)) for v in df_raw.iloc[header_idx].tolist()]
        initial_cargo_idx = next(
            (idx for idx, key in enumerate(row_keys) if key in _CARGO_COL_CANDIDATES),
            None,
        )
        if initial_cargo_idx is None:
            continue

        headers, data_start_idx = _build_multilevel_headers(df_raw, header_idx, initial_cargo_idx)
        df_data = df_raw.iloc[data_start_idx:].copy()
        if df_data.empty:
            continue

        real_cargo_idx = _resolve_real_cargo_col_index(df_data, initial_cargo_idx)

        # Si es IPER / soporte, recolectar solo los cargos para cruce en auditoría
        if categoria == "IPER" or tipo_archivo == "IPER / GTC 45":
            for v in df_data.iloc[:, real_cargo_idx].tolist():
                c_raw = _clean_cell(v)
                if _is_valid_cargo_name(c_raw):
                    cargos_soporte[f"IPER ({filename})"].add(c_raw)
                    if c_raw not in cargos_archivo_set:
                        cargos_archivo_set.add(c_raw)
                        cargos_archivo.append(c_raw)
            continue

        # Identificar columnas de exámenes por nombre (incluyendo subencabezados concatenados)
        exam_list_idx = next(
            (
                idx
                for idx, h in enumerate(headers)
                if idx != real_cargo_idx and _norm_key(h) in _EXAM_LIST_COL_CANDIDATES
            ),
            None,
        )

        exam_flag_cols: list[tuple[int, str]] = []
        for idx, h in enumerate(headers):
            if idx in {initial_cargo_idx, real_cargo_idx, exam_list_idx}:
                continue
            plain_h = _strip_accents(h).upper()
            matched_canon = None
            for canonico, patrones in _EXAM_SYNONYMS:
                if any(re.search(pat, plain_h, re.IGNORECASE) for pat in patrones):
                    matched_canon = canonico
                    break
            if matched_canon:
                exam_flag_cols.append((idx, matched_canon))

        momento = categoria if categoria in {"INGRESO", "PERIODICO", "EGRESO"} else "INGRESO"
        cargos_vistos_en_hoja: set[str] = set()

        for _, row in df_data.iterrows():
            cargo_raw = _clean_cell(row.iloc[real_cargo_idx])
            if not _is_valid_cargo_name(cargo_raw):
                continue

            if cargo_raw not in cargos_archivo_set:
                cargos_archivo_set.add(cargo_raw)
                cargos_archivo.append(cargo_raw)

            cargo_key = _norm_key(cargo_raw)
            if cargo_key in cargos_vistos_en_hoja:
                dup_key = f"dup:{momento}:{cargo_key}"
                if dup_key not in seen_hallazgos:
                    seen_hallazgos.add(dup_key)
                    hallazgos.append(
                        {
                            "tipo": "cruce_fila",
                            "severidad": "media",
                            "origen": f"{filename} :: {sheet_name}",
                            "detalle": f"Cargo duplicado en la misma hoja ({sheet_name}): '{cargo_raw}'.",
                        }
                    )
            cargos_vistos_en_hoja.add(cargo_key)

            examenes_fila: set[str] = set()
            for col_idx, canonico in exam_flag_cols:
                cell_val = _clean_cell(row.iloc[col_idx])
                if _is_applicable_marker(cell_val, positive_markers):
                    examenes_fila.add(canonico)

            if exam_list_idx is not None:
                for item in separar_items_clinicos(_clean_cell(row.iloc[exam_list_idx])):
                    examenes_fila.add(item)

            if cargo_raw not in cargos_por_momento[momento]:
                cargos_por_momento[momento][cargo_raw] = set()
            cargos_por_momento[momento][cargo_raw].update(examenes_fila)

    return tipo_archivo, cargos_archivo


def _extract_cargos_from_document_text(texto: str) -> list[str]:
    """Extrae nombres de cargo desde perfiles de cargo o documentos PDF/DOCX."""
    encontrados: list[str] = []
    vistos: set[str] = set()
    for m in re.finditer(
        r"(?:Nombre\s+del\s+cargo|Cargo|Puesto\s+de\s+trabajo|Perfil\s+del\s+cargo)\s*[:\-]\s*([^\n|]{3,80})",
        texto,
        re.IGNORECASE,
    ):
        cand = _clean_cell(m.group(1))
        cand = re.split(r"\b(?:[AÁ]rea|Proceso|Dependencia|Jefe|Nivel|C[oó]digo|Fecha)\s*[:\-]", cand, flags=re.IGNORECASE)[0].strip(" -–:|")
        if _is_valid_cargo_name(cand):
            k = _norm_key(cand)
            if k not in vistos:
                vistos.add(k)
                encontrados.append(cand)
    return encontrados


def _parse_pdf_file(
    filename: str,
    content: bytes,
    metadata: dict[str, Optional[str]],
    pestanas_mapeadas: list[dict[str, str]],
    cargos_soporte: dict[str, set[str]],
    hallazgos: list[dict[str, Any]],
    seen_hallazgos: set[str],
) -> tuple[str, list[str]]:
    paginas: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                txt = page.extract_text(layout=False) or ""
                if txt.strip():
                    paginas.append(txt)
    except Exception as exc:
        raise ValueError(f"No se pudo leer el archivo PDF '{filename}'.") from exc

    texto = "\n".join(paginas)
    tipo_archivo = _classify_file_type(filename, texto)
    categoria_pdf = (
        "IPER" if tipo_archivo == "IPER / GTC 45"
        else "VACUNAS" if tipo_archivo == "Vacunación"
        else "BIOFISICOS" if tipo_archivo == "Profesiograma"
        else "OTRA"
    )
    pestanas_mapeadas.append(
        {"archivo": filename, "pestana": "PDF", "categoria": categoria_pdf}
    )

    _extract_metadata_from_text(texto, metadata)
    _scan_outdated_norms(texto, filename, tipo_archivo, hallazgos, seen_hallazgos)

    cargos_doc = _extract_cargos_from_document_text(texto)
    for c in cargos_doc:
        cargos_soporte[f"{tipo_archivo} ({filename})"].add(c)
    return tipo_archivo, cargos_doc


def _parse_docx_file(
    filename: str,
    content: bytes,
    metadata: dict[str, Optional[str]],
    pestanas_mapeadas: list[dict[str, str]],
    cargos_soporte: dict[str, set[str]],
    hallazgos: list[dict[str, Any]],
    seen_hallazgos: set[str],
) -> tuple[str, list[str]]:
    """Lee `.docx` en memoria usando stdlib (`zipfile` + XML) sin dependencias externas."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception as exc:
        raise ValueError(f"No se pudo leer el archivo Word '{filename}'.") from exc

    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

    lines: list[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        joined = _clean_cell("".join(texts))
        if joined:
            lines.append(joined)

    texto = "\n".join(lines)
    tipo_archivo = _classify_file_type(filename, texto)
    pestanas_mapeadas.append(
        {"archivo": filename, "pestana": "DOCX", "categoria": "PERFIL" if tipo_archivo == "Perfil de cargo" else "OTRA"}
    )

    _extract_metadata_from_text(texto, metadata)
    _scan_outdated_norms(texto, filename, tipo_archivo, hallazgos, seen_hallazgos)

    cargos_doc = _extract_cargos_from_document_text(texto)
    for c in cargos_doc:
        cargos_soporte[f"{tipo_archivo} ({filename})"].add(c)
    return tipo_archivo, cargos_doc


def _build_matrix_rows_for_ges(
    cargos: list[str],
    bateria: list[str],
    ingresos_union: set[str],
    periodicos_union: set[str],
    egresos_union: set[str],
    observacion_general: str,
) -> list[dict[str, str]]:
    cargo_label = " / ".join(cargos) if len(cargos) <= 4 else f"{cargos[0]} (+{len(cargos) - 1} cargos)"
    filas: list[dict[str, str]] = []

    for examen in bateria:
        meta = _EXAM_METADATA.get(
            examen,
            {
                "peligro": "Exposición específica del cargo según IPER / GTC 45",
                "actividad": "Actividad operativa asociada al cargo",
                "efecto": "Alteración clínica asociada al agente de exposición",
                "objetivo": f"Tamizaje y vigilancia médica mediante {examen}",
                "egreso": "NO",
                "post_incapacidad": "NO",
                "periodicidad": "Anual según criterio médico ocupacional",
                "marco": "Decreto 1072/2015, Res. 0312/2019, Res. 1843/2025",
                "justificacion": f"Paraclínico {examen} definido en batería del grupo de exposición similar.",
            },
        )
        en_ingreso = "SI" if (examen in ingresos_union or not ingresos_union) else "NO"
        en_periodico = "SI" if examen in periodicos_union else "NO"
        en_egreso = "SI" if (examen in egresos_union or meta["egreso"] == "SI") else "NO"
        en_post = meta["post_incapacidad"]

        filas.append(
            {
                "Cargo": cargo_label,
                "Peligro / Riesgo": meta["peligro"],
                "Actividad / Exposición": meta["actividad"],
                "Efecto / Alteración": meta["efecto"],
                "Objetivo del Examen": meta["objetivo"],
                "Examen / Paraclínico": examen,
                "Ingreso": en_ingreso,
                "Periódico": en_periodico,
                "Egreso": en_egreso,
                "Post-Incapacidad": en_post,
                "Periodicidad / Criterio": meta["periodicidad"],
                "Marco Normativo": meta["marco"],
                "Justificación Técnica / Médica": meta["justificacion"],
                "Proyección Probabilística": "Pendiente redacción externa (Fase 4/5)",
                "Observación / Dictamen": observacion_general,
            }
        )

    return filas


def _matrix_to_tsv(filas: list[dict[str, str]]) -> str:
    header = "\t".join(COLUMNAS_MATRIZ_15)
    body = [
        "\t".join(_clean_cell(row.get(col, "")) for col in COLUMNAS_MATRIZ_15)
        for row in filas
    ]
    return "\n".join([header, *body])


def analizar_profesiogramas(archivos: list[tuple[str, bytes]]) -> dict[str, Any]:
    """Ejecuta Fases 1 a 4 en memoria sobre un lote acumulativo de `.xlsx`, `.xlsm`, `.pdf` y `.docx`."""
    metadata: dict[str, Optional[str]] = {
        "razon_social": None,
        "nit": None,
        "ciiu": None,
        "nivel_riesgo": None,
    }
    pestanas_mapeadas: list[dict[str, str]] = []
    archivos_clasificados: list[dict[str, Any]] = []
    cargos_por_momento: dict[str, dict[str, set[str]]] = {
        "INGRESO": {},
        "PERIODICO": {},
        "EGRESO": {},
    }
    cargos_soporte: dict[str, set[str]] = defaultdict(set)
    hallazgos: list[dict[str, Any]] = []
    seen_hallazgos: set[str] = set()

    for filename, content in archivos:
        lower = filename.lower()
        if lower.endswith((".xlsx", ".xlsm")):
            tipo, cargos_doc = _parse_excel_file(
                filename=filename,
                content=content,
                metadata=metadata,
                pestanas_mapeadas=pestanas_mapeadas,
                cargos_por_momento=cargos_por_momento,
                cargos_soporte=cargos_soporte,
                hallazgos=hallazgos,
                seen_hallazgos=seen_hallazgos,
            )
        elif lower.endswith(".pdf"):
            tipo, cargos_doc = _parse_pdf_file(
                filename=filename,
                content=content,
                metadata=metadata,
                pestanas_mapeadas=pestanas_mapeadas,
                cargos_soporte=cargos_soporte,
                hallazgos=hallazgos,
                seen_hallazgos=seen_hallazgos,
            )
        elif lower.endswith(".docx"):
            tipo, cargos_doc = _parse_docx_file(
                filename=filename,
                content=content,
                metadata=metadata,
                pestanas_mapeadas=pestanas_mapeadas,
                cargos_soporte=cargos_soporte,
                hallazgos=hallazgos,
                seen_hallazgos=seen_hallazgos,
            )
        else:
            continue

        archivos_clasificados.append(
            {
                "archivo": filename,
                "tipo": tipo,
                "cargos_detectados": cargos_doc,
            }
        )

    # ------------------------------------------------------------------
    # Auditoría y conciliación entre hojas, soportes e IPER/Perfiles
    # ------------------------------------------------------------------
    categorias_presentes = {p["categoria"] for p in pestanas_mapeadas}
    tipos_archivos_presentes = {a["tipo"] for a in archivos_clasificados}

    if "IPER" not in categorias_presentes and "IPER / GTC 45" not in tipos_archivos_presentes:
        hallazgos.append(
            {
                "tipo": "soporte_faltante",
                "severidad": "alta",
                "origen": "Lote cargado",
                "detalle": "No se detectó matriz IPER / GTC 45 en los archivos cargados para soportar la exposición por cargo.",
            }
        )
    if "EGRESO" not in categorias_presentes and cargos_por_momento["INGRESO"]:
        hallazgos.append(
            {
                "tipo": "soporte_faltante",
                "severidad": "media",
                "origen": "Lote cargado",
                "detalle": "No se detectó pestaña EGRESO; se aplicaron reglas deterministas de Egreso (Res. 1843/2025).",
            }
        )
    if "VACUNAS" not in categorias_presentes and "Vacunación" not in tipos_archivos_presentes:
        hallazgos.append(
            {
                "tipo": "soporte_faltante",
                "severidad": "baja",
                "origen": "Lote cargado",
                "detalle": "No se cargó esquema/pestaña de VACUNAS para validar exposición biológica.",
            }
        )

    # Consolidar cargos del profesiograma
    cargo_canonical_name: dict[str, str] = {}
    cargos_en_momento_norm: dict[str, dict[str, set[str]]] = {
        "INGRESO": {},
        "PERIODICO": {},
        "EGRESO": {},
    }
    for momento in ("INGRESO", "PERIODICO", "EGRESO"):
        for cargo_raw, exams in cargos_por_momento[momento].items():
            key = _norm_key(cargo_raw)
            if key not in cargo_canonical_name:
                cargo_canonical_name[key] = cargo_raw
            cargos_en_momento_norm[momento].setdefault(key, set()).update(exams)

    todos_cargos_keys = sorted(cargo_canonical_name.keys())

    # Cruce de cargos en IPER / Perfiles de cargo vs Profesiograma
    for fuente, cargos_set in cargos_soporte.items():
        for c_soporte in sorted(cargos_set):
            ckey = _norm_key(c_soporte)
            if ckey not in cargo_canonical_name:
                hallazgos.append(
                    {
                        "tipo": "cargo_omitido",
                        "severidad": "alta",
                        "origen": fuente,
                        "detalle": f"Cargo '{c_soporte}' aparece en {fuente} pero falta en el Profesiograma.",
                    }
                )

    has_ingreso = bool(cargos_en_momento_norm["INGRESO"])
    has_periodico = bool(cargos_en_momento_norm["PERIODICO"])
    has_egreso = bool(cargos_en_momento_norm["EGRESO"])

    swaps_reportados: set[tuple[str, str]] = set()

    for ckey in todos_cargos_keys:
        cname = cargo_canonical_name[ckey]
        in_ing = ckey in cargos_en_momento_norm["INGRESO"]
        in_per = ckey in cargos_en_momento_norm["PERIODICO"]
        in_egr = ckey in cargos_en_momento_norm["EGRESO"]

        if has_ingreso and has_periodico:
            if in_ing and not in_per:
                hallazgos.append(
                    {
                        "tipo": "cargo_omitido",
                        "severidad": "alta",
                        "origen": "Conciliación INGRESO vs PERIÓDICO",
                        "detalle": f"Cargo '{cname}' aparece en INGRESO pero está omitido en PERIÓDICO.",
                    }
                )
            elif in_per and not in_ing:
                hallazgos.append(
                    {
                        "tipo": "cargo_omitido",
                        "severidad": "alta",
                        "origen": "Conciliación PERIÓDICO vs INGRESO",
                        "detalle": f"Cargo '{cname}' aparece en PERIÓDICO pero está omitido en INGRESO.",
                    }
                )

        if has_ingreso and has_egreso and in_ing and not in_egr:
            hallazgos.append(
                {
                    "tipo": "cargo_omitido",
                    "severidad": "media",
                    "origen": "Conciliación INGRESO vs EGRESO",
                    "detalle": f"Cargo '{cname}' aparece en INGRESO pero está omitido en EGRESO.",
                }
            )

        ing_set = cargos_en_momento_norm["INGRESO"].get(ckey, set())
        per_set = cargos_en_momento_norm["PERIODICO"].get(ckey, set())
        egr_set = cargos_en_momento_norm["EGRESO"].get(ckey, set())
        union_exams = ing_set | per_set | egr_set

        if not union_exams:
            hallazgos.append(
                {
                    "tipo": "soporte_faltante",
                    "severidad": "media",
                    "origen": "Matriz de exámenes",
                    "detalle": f"Cargo '{cname}' no tiene exámenes marcados en las hojas cargadas.",
                }
            )

        # Discrepancias fuertes o posibles filas invertidas entre INGRESO y PERIÓDICO
        if in_ing and in_per and ing_set and per_set and ing_set != per_set:
            diff = ing_set ^ per_set
            jaccard = len(ing_set & per_set) / max(1, len(ing_set | per_set))
            if len(diff) >= 2 or jaccard < 0.65:
                # Buscar si hay intercambio exacto/fuerte con otro cargo
                swapped_with: Optional[str] = None
                for other_key in todos_cargos_keys:
                    if other_key == ckey:
                        continue
                    other_ing = cargos_en_momento_norm["INGRESO"].get(other_key, set())
                    other_per = cargos_en_momento_norm["PERIODICO"].get(other_key, set())
                    if other_ing and other_per and other_ing != other_per:
                        if (ing_set == other_per and per_set == other_ing) or (
                            len(ing_set ^ other_per) <= 1 and len(per_set ^ other_ing) <= 1
                        ):
                            swapped_with = other_key
                            break

                if swapped_with is not None:
                    pair = tuple(sorted((ckey, swapped_with)))
                    if pair not in swaps_reportados:
                        swaps_reportados.add(pair)
                        other_name = cargo_canonical_name[swapped_with]
                        hallazgos.append(
                            {
                                "tipo": "cruce_fila",
                                "severidad": "alta",
                                "origen": "Conciliación INGRESO vs PERIÓDICO",
                                "detalle": (
                                    f"Posibles filas invertidas entre '{cname}' y '{other_name}': "
                                    f"la batería de INGRESO de '{cname}' coincide con PERIÓDICO de '{other_name}' y viceversa."
                                ),
                            }
                        )
                else:
                    solo_ing = sorted(ing_set - per_set)
                    solo_per = sorted(per_set - ing_set)
                    hallazgos.append(
                        {
                            "tipo": "cruce_fila",
                            "severidad": "alta",
                            "origen": "Conciliación INGRESO vs PERIÓDICO",
                            "detalle": (
                                f"Discrepancia fuerte en '{cname}' entre INGRESO y PERIÓDICO. "
                                f"Solo en INGRESO: {', '.join(solo_ing) or 'ninguno'} | "
                                f"Solo en PERIÓDICO: {', '.join(solo_per) or 'ninguno'}."
                            ),
                        }
                    )

        # Perfil administrativo con exámenes de alto riesgo
        alto_riesgo_asignado = union_exams & _HIGH_RISK_EXAMS
        if alto_riesgo_asignado and _ADMIN_CARGO_RE.search(_strip_accents(cname)):
            hallazgos.append(
                {
                    "tipo": "cruce_fila",
                    "severidad": "alta",
                    "origen": "Validación cargo vs riesgo",
                    "detalle": (
                        f"Posible cruce en '{cname}': tiene asignado "
                        f"{', '.join(sorted(alto_riesgo_asignado))} pese a perfil administrativo."
                    ),
                }
            )

        if ing_set and egr_set and len(egr_set) > len(ing_set):
            hallazgos.append(
                {
                    "tipo": "cruce_fila",
                    "severidad": "media",
                    "origen": "Conciliación INGRESO vs EGRESO",
                    "detalle": f"Cargo '{cname}' tiene más exámenes en EGRESO ({len(egr_set)}) que en INGRESO ({len(ing_set)}).",
                }
            )

    # ------------------------------------------------------------------
    # Agrupación GES ("Agrupar") por batería equivalente normalizada
    # ------------------------------------------------------------------
    ges_buckets: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for ckey in todos_cargos_keys:
        cname = cargo_canonical_name[ckey]
        bateria_set = (
            cargos_en_momento_norm["INGRESO"].get(ckey, set())
            | cargos_en_momento_norm["PERIODICO"].get(ckey, set())
            | cargos_en_momento_norm["EGRESO"].get(ckey, set())
        )
        if not bateria_set:
            bateria_set = {"Evaluación Médica Ocupacional"}
        signature = tuple(sorted(bateria_set))
        ges_buckets[signature].append(cname)

    observacion_general = (
        f"Revisar {len(hallazgos)} hallazgo(s) de auditoría antes de cierre."
        if hallazgos
        else "Sin hallazgos críticos de conciliación."
    )

    grupos_ges: list[dict[str, Any]] = []
    sorted_buckets = sorted(
        ges_buckets.items(),
        key=lambda item: (-len(item[1]), -len(item[0])),
    )

    for idx, (signature, cargos_list) in enumerate(sorted_buckets, start=1):
        codigo_ges = f"GES-{idx:02d}"
        bateria_list = list(signature)

        ing_union: set[str] = set()
        per_union: set[str] = set()
        egr_union: set[str] = set()
        for cname in cargos_list:
            ckey = _norm_key(cname)
            ing_union |= cargos_en_momento_norm["INGRESO"].get(ckey, set())
            per_union |= cargos_en_momento_norm["PERIODICO"].get(ckey, set())
            egr_union |= cargos_en_momento_norm["EGRESO"].get(ckey, set())

        matriz_filas = _build_matrix_rows_for_ges(
            cargos=cargos_list,
            bateria=bateria_list,
            ingresos_union=ing_union,
            periodicos_union=per_union,
            egresos_union=egr_union,
            observacion_general=observacion_general,
        )
        matriz_tsv = _matrix_to_tsv(matriz_filas)

        paquete_obj = {
            "empresa": metadata,
            "grupo_ges": codigo_ges,
            "cargos": cargos_list,
            "bateria_normalizada": bateria_list,
            "hallazgos_relevantes": [
                h for h in hallazgos if h["severidad"] in {"alta", "media"}
            ][:25],
            "columnas_matriz": list(COLUMNAS_MATRIZ_15),
            "matriz_15_col": matriz_filas,
        }
        paquete_gemini = json.dumps(paquete_obj, ensure_ascii=False, indent=2)

        grupos_ges.append(
            {
                "codigo_ges": codigo_ges,
                "cargos": cargos_list,
                "total_cargos": len(cargos_list),
                "bateria_examenes": bateria_list,
                "total_examenes": len(bateria_list),
                "matriz_15_col": matriz_filas,
                "matriz_tsv": matriz_tsv,
                "paquete_gemini": paquete_gemini,
            }
        )

    return {
        "metadata_empresa": metadata,
        "archivos_procesados": [name for name, _ in archivos],
        "archivos_clasificados": archivos_clasificados,
        "pestanas_mapeadas": pestanas_mapeadas,
        "total_cargos": len(todos_cargos_keys),
        "total_grupos_ges": len(grupos_ges),
        "total_hallazgos": len(hallazgos),
        "hallazgos": hallazgos,
        "columnas_matriz": list(COLUMNAS_MATRIZ_15),
        "grupos_ges": grupos_ges,
    }
