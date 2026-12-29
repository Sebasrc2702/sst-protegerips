"use client";

import { ChangeEvent, Fragment, useMemo, useState } from "react";
import { api, ApiError, Empresa, HcBatchResponse, Opcion } from "@/lib/api";

interface HcExtractorPanelProps {
  empresa: Empresa | null;
  opcion: Opcion;
  sessionKey?: string | null;
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback abajo
  }
  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

export function HcExtractorPanel({
  empresa,
  opcion,
  sessionKey,
}: HcExtractorPanelProps) {
  const [batch, setBatch] = useState<HcBatchResponse | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [filterText, setFilterText] = useState("");
  const [onlyCapa2, setOnlyCapa2] = useState(false);
  const [expandedRow, setExpandedRow] = useState<number | null>(null);

  async function handlePdfUpload(event: ChangeEvent<HTMLInputElement>) {
    const fileList = event.target.files;
    if (!fileList || fileList.length === 0) return;

    const files = Array.from(fileList);
    setError(null);
    setCopiedKey(null);
    setExpandedRow(null);
    setProcessing(true);

    try {
      const result = await api.extraerHistoriasPdf(
        files,
        empresa?.id ?? null,
        opcion.id,
        sessionKey ?? null
      );
      setBatch(result);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "No se pudieron procesar los archivos PDF."
      );
    } finally {
      setProcessing(false);
      event.target.value = "";
    }
  }

  async function handleCopy(key: string, text: string) {
    const ok = await copyToClipboard(text);
    if (ok) {
      setCopiedKey(key);
      setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 2200);
    } else {
      setError("No se pudo copiar al portapapeles desde este navegador.");
    }
  }

  const filteredRows = useMemo(() => {
    if (!batch) return [];
    const q = filterText.trim().toLowerCase();
    return batch.resultados
      .map((item, idx) => ({ item, idx }))
      .filter(({ item }) => {
        if (onlyCapa2 && item.capa !== "capa_2_generico") return false;
        if (!q) return true;
        return (
          item.archivo.toLowerCase().includes(q) ||
          (item.datos.Identificacion || "").toLowerCase().includes(q) ||
          (item.datos.Nombre_Completo || "").toLowerCase().includes(q) ||
          (item.datos.Concepto_Aptitud || "").toLowerCase().includes(q)
        );
      });
  }, [batch, filterText, onlyCapa2]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-panel p-4 shadow-card">
        <div>
          <p className="text-xs font-semibold text-ink">
            Extractor de Historias Clínicas (PDF → TSV para sábana Excel)
          </p>
          <p className="mt-0.5 text-xs text-muted">
            Capa 1: plantilla SIMEDI · Capa 2: extractor genérico por sinónimos. Procesamiento
            en memoria sin guardar PDFs ni datos clínicos en base de datos.
          </p>
        </div>

        <label className="cursor-pointer rounded-md bg-brand px-4 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover">
          {processing ? "Procesando PDFs..." : "Seleccionar PDF(s)"}
          <input
            type="file"
            accept=".pdf"
            multiple
            onChange={handlePdfUpload}
            disabled={processing}
            className="hidden"
          />
        </label>
      </div>

      {error && (
        <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {!batch ? (
        <div className="rounded-lg border border-dashed border-fieldborder bg-panel p-12 text-center shadow-card">
          <p className="text-sm font-semibold text-ink">
            Adjunta uno o varios archivos PDF de historias clínicas ocupacionales
          </p>
          <p className="mx-auto mt-1.5 max-w-xl text-xs text-muted">
            Cada fila se genera alineada exactamente a las 157 columnas (A..FA) sin saltos de
            línea ni tabulaciones internas, lista para pegar directamente desde la columna A en
            Excel.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                PDFs procesados
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-ink tabular-nums">
                {batch.total_archivos}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                Capa 1 · SIMEDI
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-emerald-300 tabular-nums">
                {batch.total_capa_1}
              </p>
            </div>
            <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-amber-300">
                Capa 2 · Genérico (revisar)
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-amber-200 tabular-nums">
                {batch.total_capa_2}
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-panel p-4 shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs font-semibold text-ink">
                  Bloque TSV consolidado ({batch.total_archivos} fila(s) ·{" "}
                  {batch.total_columnas_sabana} columnas exactas A..FA)
                </p>
                <p className="mt-0.5 text-xs text-muted">
                  Copia el lote completo y pégalo desde la columna A de tu sábana de Excel; las
                  columnas sin dato se rellenan vacías entre tabuladores.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleCopy("batch", batch.bloque_tsv)}
                  className="rounded-md bg-brand px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover"
                >
                  {copiedKey === "batch" ? "Lote copiado" : "Copiar lote TSV"}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    handleCopy(
                      "batch_headers",
                      `${batch.encabezado_tsv}\n${batch.bloque_tsv}`
                    )
                  }
                  className="rounded-md border border-fieldborder bg-sidebar px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-elevated"
                >
                  {copiedKey === "batch_headers"
                    ? "Copiado con encabezados"
                    : "Copiar con encabezados"}
                </button>
              </div>
            </div>
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-sidebar px-4 py-3">
              <input
                type="text"
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                placeholder="Filtrar por archivo, identificación o nombre..."
                className="w-72 rounded-md border border-fieldborder bg-field px-3 py-1.5 text-xs text-ink placeholder-slate-500 outline-none focus:border-brand-accent"
              />
              <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-amber-200">
                <input
                  type="checkbox"
                  checked={onlyCapa2}
                  onChange={(e) => setOnlyCapa2(e.target.checked)}
                  className="rounded border-fieldborder bg-field accent-teal-500"
                />
                Solo Capa 2 (revisión rápida)
              </label>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-3">Archivo</th>
                    <th className="px-4 py-3">Capa</th>
                    <th className="px-4 py-3">Identificación</th>
                    <th className="px-4 py-3">Nombre</th>
                    <th className="px-4 py-3">Resultados</th>
                    <th className="px-4 py-3 text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filteredRows.map(({ item, idx }) => {
                    const isCapa2 = item.capa === "capa_2_generico";
                    const isExpanded = expandedRow === idx;
                    const rowKey = `row_${idx}`;
                    return (
                      <Fragment key={rowKey}>
                        <tr
                          className={
                            isCapa2
                              ? "bg-amber-500/5 hover:bg-amber-500/10"
                              : "hover:bg-elevated"
                          }
                        >
                          <td className="px-4 py-3 font-mono text-ink">{item.archivo}</td>
                          <td className="px-4 py-3">
                            {isCapa2 ? (
                              <span
                                title="Extraído por sinónimos (Capa 2). Recomendada revisión rápida antes de pegar en Excel."
                                className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-200"
                              >
                                Capa 2 · Revisar
                              </span>
                            ) : (
                              <span className="inline-flex items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                                Capa 1 · SIMEDI
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono font-medium text-ink tabular-nums">
                            {item.datos.Identificacion || "—"}
                          </td>
                          <td className="px-4 py-3 text-ink">
                            {item.datos.Nombre_Completo || "—"}
                          </td>
                          <td className="max-w-[220px] truncate px-4 py-3 text-muted">
                            {item.datos.Concepto_Aptitud || "—"}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedRow(isExpanded ? null : idx)
                                }
                                className="rounded-md border border-fieldborder bg-sidebar px-2.5 py-1 text-[11px] font-medium text-muted transition hover:bg-elevated hover:text-ink"
                              >
                                {isExpanded ? "Ocultar" : "Revisar"}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleCopy(rowKey, item.fila_tsv)}
                                className="rounded-md bg-brand px-2.5 py-1 text-[11px] font-medium text-ink transition hover:bg-brand-hover"
                              >
                                {copiedKey === rowKey ? "Copiada" : "Copiar fila"}
                              </button>
                            </div>
                          </td>
                        </tr>
                        {isExpanded && (
                          <tr className="bg-sidebar/80">
                            <td colSpan={6} className="px-4 py-4">
                              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                                {batch.campos_extraidos.map((col) => (
                                  <div
                                    key={col}
                                    className="rounded-md border border-border bg-panel px-3 py-2"
                                  >
                                    <p className="font-mono text-[10px] uppercase text-muted">
                                      {col}
                                    </p>
                                    <p className="mt-0.5 break-words text-xs text-ink">
                                      {item.datos[col] || "—"}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                  {filteredRows.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-muted">
                        No hay filas que coincidan con el filtro.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
