"use client";

import { ChangeEvent, FormEvent, useMemo, useState } from "react";
import {
  api,
  ApiError,
  DiagnosticoAnalysis,
  Empresa,
  Opcion,
} from "@/lib/api";

interface DiagnosticosViewProps {
  empresa: Empresa | null;
  opcion: Opcion;
}

export function DiagnosticosView({ empresa, opcion }: DiagnosticosViewProps) {
  const [analysis, setAnalysis] = useState<DiagnosticoAnalysis | null>(null);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [filterId, setFilterId] = useState("");
  const [onlyPending, setOnlyPending] = useState(false);
  const [selectedRowIndex, setSelectedRowIndex] = useState<number | null>(null);
  const [formValues, setFormValues] = useState<Record<string, string>>({});

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;

    setError(null);
    setNotice(null);
    setUploading(true);
    try {
      const result = await api.analizarDiagnostico(
        file,
        empresa?.id ?? null,
        opcion.id
      );
      setAnalysis(result);
      setSelectedRowIndex(result.records[0]?.row_index ?? null);
      setFormValues({});
      setNotice(`Sábana "${result.filename}" analizada en memoria y auditada.`);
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
      if (onlyPending && rec.total_core_vacias === 0) return false;
      if (term && !rec.identificacion.toLowerCase().includes(term)) return false;
      return true;
    });
  }, [analysis, filterId, onlyPending]);

  const selectedRecord = useMemo(() => {
    if (!analysis || selectedRowIndex === null) return null;
    return analysis.records.find((r) => r.row_index === selectedRowIndex) || null;
  }, [analysis, selectedRowIndex]);

  async function handleSaveEmptyCore(event: FormEvent) {
    event.preventDefault();
    if (!analysis || !selectedRecord) return;

    const payloadValues: Record<string, string> = {};
    for (const field of selectedRecord.core_vacias) {
      const val = (formValues[field.columna] || "").trim();
      if (val) {
        payloadValues[field.columna] = val;
      }
    }

    if (Object.keys(payloadValues).length === 0) {
      setError("Ingresa al menos un valor en las columnas CORE vacías antes de guardar.");
      return;
    }

    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      const updated = await api.completarDiagnostico({
        session_key: analysis.session_key,
        row_index: selectedRecord.row_index,
        valores: payloadValues,
        empresa_id: empresa?.id ?? null,
        opcion_id: opcion.id,
      });
      setAnalysis(updated);
      setFormValues({});
      setNotice(
        `Se completaron ${updated.updated_count ?? 0} campo(s) CORE vacíos para ${selectedRecord.identificacion} (sin sobrescribir datos existentes).`
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "No se pudieron guardar los cambios."
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-teal-400">
            DCS-INF-01 · Procesamiento en memoria
          </p>
          <h2 className="mt-1 text-xl font-semibold text-slate-100">
            Diagnósticos de Condiciones de Salud
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            {empresa
              ? `Empresa activa: ${empresa.razon_social} (NIT ${empresa.nit})`
              : "Selecciona una empresa en la barra lateral para asociar la trazabilidad por NIT."}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="cursor-pointer rounded border border-teal-500/60 bg-teal-600/90 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-teal-600">
            {uploading ? "Analizando..." : "Cargar sábana .xlsx"}
            <input
              type="file"
              accept=".xlsx"
              onChange={handleFileChange}
              disabled={uploading}
              className="hidden"
            />
          </label>

          {analysis && (
            <a
              href={api.getDescargaUrl(analysis.session_key)}
              className="rounded border border-border bg-surface px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:border-teal-500/60"
            >
              Descargar .xlsx actualizado
            </a>
          )}
        </div>
      </header>

      {error && (
        <div className="rounded border border-rose-900/80 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      {notice && (
        <div className="rounded border border-teal-900/80 bg-teal-950/40 px-4 py-2.5 text-xs text-teal-200">
          {notice}
        </div>
      )}

      {!analysis ? (
        <div className="rounded-md border border-dashed border-border bg-panel p-10 text-center">
          <p className="text-sm font-medium text-slate-200">
            Carga una sábana EMO en formato `.xlsx` para iniciar el diagnóstico
          </p>
          <p className="mt-1 text-xs text-slate-400">
            El archivo se procesa exclusivamente en memoria (Habeas Data / Res. 1995 de 1999) y
            permite completar únicamente columnas CORE vacías por identificación.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-md border border-border bg-panel p-4">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Total filas
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-slate-100 tabular-nums">
                {analysis.total_filas}
              </p>
            </div>
            <div className="rounded-md border border-border bg-panel p-4">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Identificaciones únicas ({analysis.id_col})
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-teal-300 tabular-nums">
                {analysis.identificaciones_unicas}
              </p>
            </div>
            <div className="rounded-md border border-border bg-panel p-4">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">
                Columnas 100% vacías
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-amber-300 tabular-nums">
                {analysis.total_columnas_vacias}
              </p>
            </div>
          </div>

          {analysis.columnas_vacias.length > 0 && (
            <div className="rounded-md border border-border bg-panel p-4">
              <p className="text-xs font-medium text-slate-300">
                Columnas 100% vacías detectadas ({analysis.columnas_vacias.length})
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {analysis.columnas_vacias.map((col) => (
                  <span
                    key={col}
                    className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-slate-300"
                  >
                    {col}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-md border border-border bg-panel lg:col-span-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
                <input
                  type="text"
                  value={filterId}
                  onChange={(e) => setFilterId(e.target.value)}
                  placeholder="Filtrar por Identificación..."
                  className="w-56 rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
                />
                <label className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={onlyPending}
                    onChange={(e) => setOnlyPending(e.target.checked)}
                    className="rounded border-border bg-surface"
                  />
                  Solo con vacíos CORE
                </label>
              </div>

              <div className="max-h-[440px] overflow-y-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 border-b border-border bg-surface text-[11px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Fila</th>
                      <th className="px-4 py-2.5 font-medium">Identificación</th>
                      <th className="px-4 py-2.5 text-right font-medium">CORE vacías</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {filteredRecords.map((rec) => {
                      const active = rec.row_index === selectedRowIndex;
                      return (
                        <tr
                          key={rec.row_index}
                          onClick={() => {
                            setSelectedRowIndex(rec.row_index);
                            setFormValues({});
                            setError(null);
                          }}
                          className={`cursor-pointer transition ${
                            active
                              ? "bg-teal-950/40 text-teal-100"
                              : "hover:bg-surface/70 text-slate-200"
                          }`}
                        >
                          <td className="px-4 py-2 font-mono text-slate-400 tabular-nums">
                            #{rec.fila_excel}
                          </td>
                          <td className="px-4 py-2 font-mono tabular-nums">
                            {rec.identificacion}
                          </td>
                          <td className="px-4 py-2 text-right font-mono tabular-nums">
                            <span
                              className={`inline-block rounded border px-2 py-0.5 text-[11px] ${
                                rec.total_core_vacias === 0
                                  ? "border-emerald-800/70 bg-emerald-950/40 text-emerald-300"
                                  : "border-amber-800/70 bg-amber-950/40 text-amber-200"
                              }`}
                            >
                              {rec.total_core_vacias} / {rec.total_core}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                    {filteredRecords.length === 0 && (
                      <tr>
                        <td colSpan={3} className="px-4 py-6 text-center text-slate-500">
                          No hay registros que coincidan con el filtro.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-md border border-border bg-panel p-5 lg:col-span-6">
              {!selectedRecord ? (
                <p className="text-xs text-slate-400">
                  Selecciona un registro de la tabla para completar sus columnas CORE vacías.
                </p>
              ) : (
                <>
                  <div className="border-b border-border pb-3">
                    <p className="text-[11px] uppercase tracking-wider text-slate-400">
                      Registro seleccionado · Fila Excel #{selectedRecord.fila_excel}
                    </p>
                    <h3 className="mt-0.5 font-mono text-base font-semibold text-slate-100 tabular-nums">
                      {selectedRecord.identificacion}
                    </h3>
                  </div>

                  {selectedRecord.core_vacias.length === 0 ? (
                    <div className="mt-4 rounded border border-emerald-900/70 bg-emerald-950/30 p-4 text-xs text-emerald-200">
                      Todas las columnas CORE de este registro ya contienen información.
                    </div>
                  ) : (
                    <form onSubmit={handleSaveEmptyCore} className="mt-4 space-y-3">
                      <p className="text-[11px] text-slate-400">
                        Solo se muestran las {selectedRecord.core_vacias.length} columnas CORE
                        vacías. Los datos existentes nunca se sobrescriben.
                      </p>

                      <div className="max-h-[320px] space-y-3 overflow-y-auto pr-1">
                        {selectedRecord.core_vacias.map((field) => (
                          <div key={field.columna}>
                            <label className="mb-1 block text-xs font-medium text-slate-300">
                              {field.columna}
                            </label>
                            {field.multilinea ? (
                              <textarea
                                rows={2}
                                value={formValues[field.columna] || ""}
                                onChange={(e) =>
                                  setFormValues((prev) => ({
                                    ...prev,
                                    [field.columna]: e.target.value,
                                  }))
                                }
                                placeholder="Pegar o escribir dato clínico..."
                                className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
                              />
                            ) : (
                              <input
                                type="text"
                                value={formValues[field.columna] || ""}
                                onChange={(e) =>
                                  setFormValues((prev) => ({
                                    ...prev,
                                    [field.columna]: e.target.value,
                                  }))
                                }
                                placeholder="Completar campo..."
                                className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
                              />
                            )}
                          </div>
                        ))}
                      </div>

                      <button
                        type="submit"
                        disabled={saving}
                        className="w-full rounded border border-teal-500/60 bg-teal-600/90 px-4 py-2 text-xs font-medium text-white transition hover:bg-teal-600 disabled:opacity-50"
                      >
                        {saving ? "Guardando..." : "Guardar columnas CORE vacías"}
                      </button>
                    </form>
                  )}
                </>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
