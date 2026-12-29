"use client";

import { ChangeEvent, useMemo, useState } from "react";
import {
  api,
  ApiError,
  DiagnosticoAnalysis,
  Empresa,
  Opcion,
} from "@/lib/api";
import { HcExtractorPanel } from "@/components/HcExtractorPanel";

interface DiagnosticosViewProps {
  empresa: Empresa | null;
  opcion: Opcion;
  onEmpresasSynced?: (empresas: Empresa[]) => void;
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback abajo
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

export function DiagnosticosView({
  empresa,
  opcion,
  onEmpresasSynced,
}: DiagnosticosViewProps) {
  const [activeTab, setActiveTab] = useState<"sabana" | "pdf">("sabana");
  const [analysis, setAnalysis] = useState<DiagnosticoAnalysis | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const [filterId, setFilterId] = useState("");
  const [onlySinExamenes, setOnlySinExamenes] = useState(true);
  const [selectedRowIndex, setSelectedRowIndex] = useState<number | null>(null);

  async function handleCopy(key: string, text: string, label: string) {
    if (!text) {
      setError(`No hay filas disponibles para ${label}.`);
      return;
    }
    setError(null);
    const ok = await copyText(text);
    if (ok) {
      setCopiedKey(key);
      setNotice(`${label} copiado al portapapeles (TSV listo para pegar en Excel).`);
      setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 2400);
    } else {
      setError("No se pudo copiar al portapapeles desde este navegador.");
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;

    setError(null);
    setNotice(null);
    setCopiedKey(null);
    setUploading(true);
    try {
      const result = await api.analizarDiagnostico(
        file,
        empresa?.id ?? null,
        opcion.id
      );
      setAnalysis(result);
      if (result.empresas_detectadas && result.empresas_detectadas.length > 0) {
        onEmpresasSynced?.(result.empresas_detectadas);
      }
      const firstIncomplete = result.records.find(
        (r) => r.estado_clinico === "incompleta_sin_examenes"
      );
      setOnlySinExamenes(result.total_incompletas_sin_examenes > 0);
      setSelectedRowIndex(
        firstIncomplete?.row_index ?? result.records[0]?.row_index ?? null
      );
      setNotice(
        `Sábana "${result.filename}" (${result.total_columnas} columnas) analizada en memoria y auditada.`
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "No se pudo analizar el archivo .xlsx."
      );
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  const filteredRecords = useMemo(() => {
    if (!analysis) return [];
    const term = filterId.trim().toLowerCase();
    return analysis.records.filter((rec) => {
      if (onlySinExamenes && rec.estado_clinico !== "incompleta_sin_examenes") {
        return false;
      }
      if (term) {
        const matches =
          rec.identificacion.toLowerCase().includes(term) ||
          rec.orden.toLowerCase().includes(term) ||
          rec.tipo_examen.toLowerCase().includes(term) ||
          rec.fecha.toLowerCase().includes(term);
        if (!matches) return false;
      }
      return true;
    });
  }, [analysis, filterId, onlySinExamenes]);

  const selectedRecord = useMemo(() => {
    if (!analysis || selectedRowIndex === null) return null;
    return analysis.records.find((r) => r.row_index === selectedRowIndex) || null;
  }, [analysis, selectedRowIndex]);

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
            DCS-INF-01 · Procesamiento en memoria
          </p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">
            Diagnósticos de Condiciones de Salud
          </h2>
          <p className="mt-1 text-xs text-muted">
            {empresa
              ? `Empresa activa: ${empresa.razon_social} (${empresa.nit ? `NIT ${empresa.nit}` : "NIT pendiente"})`
              : "Al cargar una sábana .xlsx, la empresa se registrará y asociará automáticamente a la auditoría."}
          </p>
        </div>

        {activeTab === "sabana" && (
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="cursor-pointer rounded-md bg-brand px-4 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover">
              {uploading ? "Analizando..." : "Cargar sábana .xlsx / .xlsm"}
              <input
                type="file"
                accept=".xlsx,.xlsm"
                onChange={handleFileChange}
                disabled={uploading}
                className="hidden"
              />
            </label>

            {analysis && (
              <a
                href={api.getDescargaUrl(analysis.session_key)}
                className="rounded-md border border-fieldborder bg-panel px-4 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-elevated"
              >
                Descargar .xlsx actualizado
              </a>
            )}
          </div>
        )}
      </header>

      <div className="flex items-center gap-2 border-b border-border pb-3">
        <button
          type="button"
          onClick={() => setActiveTab("sabana")}
          className={`rounded-md border px-3.5 py-2 text-xs font-medium transition ${
            activeTab === "sabana"
              ? "border-brand-border bg-brand-soft text-brand-accent"
              : "border-transparent bg-transparent text-muted hover:bg-panel hover:text-ink"
          }`}
        >
          Sábana EMO (.xlsx)
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("pdf")}
          className={`rounded-md border px-3.5 py-2 text-xs font-medium transition ${
            activeTab === "pdf"
              ? "border-brand-border bg-brand-soft text-brand-accent"
              : "border-transparent bg-transparent text-muted hover:bg-panel hover:text-ink"
          }`}
        >
          Extractor de Historias Clínicas (PDF → TSV)
        </button>
      </div>

      {activeTab === "pdf" ? (
        <HcExtractorPanel
          empresa={empresa}
          opcion={opcion}
          sessionKey={analysis?.session_key ?? null}
        />
      ) : (
        <>
          {error && (
            <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          {notice && (
            <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
              {notice}
            </div>
          )}

          {!analysis ? (
            <div className="rounded-lg border border-dashed border-fieldborder bg-panel p-12 text-center shadow-card">
              <p className="text-sm font-semibold text-ink">
                Carga una sábana EMO en formato `.xlsx` o `.xlsm` para clasificar filas y detectar
                huecos
              </p>
              <p className="mx-auto mt-1.5 max-w-xl text-xs text-muted">
                El archivo se procesa exclusivamente en memoria sin persistir datos clínicos en
                PostgreSQL, respetando el orden exacto de las 157 columnas para copy-paste TSV.
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                    Total filas ({analysis.total_columnas} col.)
                  </p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-ink tabular-nums">
                    {analysis.total_filas}
                  </p>
                </div>
                <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-4 py-3.5 shadow-card">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-amber-300">
                    Sin exámenes (huecos)
                  </p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-amber-200 tabular-nums">
                    {analysis.total_incompletas_sin_examenes}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                    Completas clínica
                  </p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-emerald-300 tabular-nums">
                    {analysis.total_completas_clinica}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                    Columnas 100% vacías
                  </p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-ink tabular-nums">
                    {analysis.total_columnas_vacias}
                  </p>
                </div>
              </div>

              <div className="rounded-lg border border-border bg-panel p-4 shadow-card">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-xs font-semibold text-ink">
                      Acciones de copy-paste TSV para Excel
                    </p>
                    <p className="mt-0.5 text-xs text-muted">
                      Conserva el orden exacto de las {analysis.total_columnas} columnas sin
                      saltos de línea ni tabulaciones internas.
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={analysis.total_incompletas_sin_examenes === 0}
                      onClick={() =>
                        handleCopy(
                          "incompletas_full",
                          analysis.tsv_incompletas_completo,
                          `Filas incompletas (${analysis.total_columnas} col.)`
                        )
                      }
                      className="rounded-md bg-brand px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {copiedKey === "incompletas_full"
                        ? "Filas incompletas copiadas"
                        : `Copiar filas incompletas (TSV completo ${analysis.total_columnas} col.)`}
                    </button>

                    <button
                      type="button"
                      disabled={analysis.total_incompletas_sin_examenes === 0}
                      onClick={() =>
                        handleCopy(
                          "claves_faltantes",
                          analysis.tsv_claves_faltantes,
                          "Clave de faltantes"
                        )
                      }
                      className="rounded-md border border-fieldborder bg-sidebar px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-elevated disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {copiedKey === "claves_faltantes"
                        ? "Clave de faltantes copiada"
                        : "Copiar clave de faltantes (Orden | Fecha | Identificacion | Tipo Examen | Faltantes)"}
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card lg:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-sidebar px-4 py-3">
                    <input
                      type="text"
                      value={filterId}
                      onChange={(e) => setFilterId(e.target.value)}
                      placeholder="Filtrar por Orden, Identificación o Tipo Examen..."
                      className="w-72 rounded-md border border-fieldborder bg-field px-3 py-1.5 text-xs text-ink placeholder-slate-500 outline-none focus:border-brand-accent"
                    />
                    <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-amber-200">
                      <input
                        type="checkbox"
                        checked={onlySinExamenes}
                        onChange={(e) => setOnlySinExamenes(e.target.checked)}
                        className="rounded border-fieldborder bg-field accent-teal-500"
                      />
                      Solo filas sin exámenes (huecos) [
                      <span className="font-mono tabular-nums">
                        {analysis.total_incompletas_sin_examenes}
                      </span>
                      ]
                    </label>
                  </div>

                  <div className="max-h-[480px] overflow-y-auto">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead className="sticky top-0 z-10 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
                        <tr>
                          <th className="px-4 py-3">Fila</th>
                          <th className="px-4 py-3">Orden</th>
                          <th className="px-4 py-3">Identificación</th>
                          <th className="px-4 py-3">Tipo Examen</th>
                          <th className="px-4 py-3 text-right">Estado</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {filteredRecords.map((rec) => {
                          const active = rec.row_index === selectedRowIndex;
                          const isHueco = rec.estado_clinico === "incompleta_sin_examenes";
                          return (
                            <tr
                              key={rec.row_index}
                              onClick={() => {
                                setSelectedRowIndex(rec.row_index);
                                setError(null);
                              }}
                              className={`cursor-pointer transition ${
                                active
                                  ? "bg-brand-soft"
                                  : "hover:bg-elevated"
                              }`}
                            >
                              <td className="px-4 py-3 font-mono text-muted tabular-nums">
                                #{rec.fila_excel}
                              </td>
                              <td className="px-4 py-3 font-mono text-ink/90 tabular-nums">
                                {rec.orden || "—"}
                              </td>
                              <td className="px-4 py-3 font-mono font-medium text-ink tabular-nums">
                                {rec.identificacion}
                              </td>
                              <td className="max-w-[160px] truncate px-4 py-3 text-muted">
                                {rec.tipo_examen || "—"}
                              </td>
                              <td className="px-4 py-3 text-right">
                                <span
                                  className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                                    isHueco
                                      ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
                                      : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                  }`}
                                >
                                  {isHueco ? "Sin exámenes" : "Completa"}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                        {filteredRecords.length === 0 && (
                          <tr>
                            <td colSpan={5} className="px-4 py-8 text-center text-muted">
                              No hay registros que coincidan con el filtro actual.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-panel p-5 shadow-card lg:col-span-5">
                  {!selectedRecord ? (
                    <p className="text-xs text-muted">
                      Selecciona una fila de la tabla para ver sus columnas faltantes o copiar su
                      TSV.
                    </p>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                        <div>
                          <p className="font-mono text-[11px] uppercase tracking-wider text-muted tabular-nums">
                            Fila Excel #{selectedRecord.fila_excel} · Orden{" "}
                            {selectedRecord.orden || "—"}
                          </p>
                          <h3 className="mt-1 font-mono text-lg font-semibold text-ink tabular-nums">
                            {selectedRecord.identificacion}
                          </h3>
                          <p className="mt-0.5 text-xs text-muted">
                            {selectedRecord.fecha || "Sin fecha"} ·{" "}
                            {selectedRecord.tipo_examen || "Sin tipo de examen"}
                          </p>
                        </div>

                        <button
                          type="button"
                          onClick={() =>
                            handleCopy(
                              `selected_${selectedRecord.row_index}`,
                              selectedRecord.fila_tsv,
                              `Fila #${selectedRecord.fila_excel} (${analysis.total_columnas} col.)`
                            )
                          }
                          className="rounded-md bg-brand px-3 py-1.5 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover"
                        >
                          {copiedKey === `selected_${selectedRecord.row_index}`
                            ? "Fila copiada"
                            : "Copiar fila seleccionada (TSV)"}
                        </button>
                      </div>

                      {selectedRecord.core_vacias.length === 0 ? (
                        <div className="mt-4 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-200">
                          Todas las columnas CORE de esta fila ya contienen información.
                        </div>
                      ) : (
                        <div className="mt-4 space-y-3">
                          <div className="flex items-center justify-between">
                            <p className="text-xs font-semibold text-ink">
                              Columnas faltantes en esta fila
                            </p>
                            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-amber-200 tabular-nums">
                              {selectedRecord.core_vacias.length} / {selectedRecord.total_core}
                            </span>
                          </div>

                          <div className="flex max-h-[360px] flex-wrap gap-1.5 overflow-y-auto rounded-md border border-border bg-sidebar p-3">
                            {selectedRecord.core_vacias.map((field) => (
                              <span
                                key={field.columna}
                                className="rounded border border-border bg-panel px-2.5 py-1 font-mono text-[11px] text-ink/90"
                              >
                                {field.columna}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
