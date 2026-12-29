"use client";

import { ChangeEvent, useMemo, useState } from "react";
import {
  api,
  ApiError,
  Empresa,
  Opcion,
  ProfesiogramaAnalysis,
} from "@/lib/api";

interface ProfesiogramasViewProps {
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

const TIPO_LABELS: Record<string, string> = {
  cargo_omitido: "Cargo omitido",
  cruce_fila: "Posible cruce / inversión",
  soporte_faltante: "Soporte faltante",
  normativa_desactualizada: "Normativa desactualizada",
};

function fileKey(file: File): string {
  return `${file.name}::${file.size}`;
}

export function ProfesiogramasView({
  empresa,
  opcion,
  onEmpresasSynced,
}: ProfesiogramasViewProps) {
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const [analysis, setAnalysis] = useState<ProfesiogramaAnalysis | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const [selectedGesCode, setSelectedGesCode] = useState<string | null>(null);
  const [hallazgoFilter, setHallazgoFilter] = useState<string>("");

  async function runAnalysis(filesToProcess: File[]) {
    if (filesToProcess.length === 0) {
      setAnalysis(null);
      setSelectedGesCode(null);
      setNotice(null);
      return;
    }

    setError(null);
    setNotice(null);
    setCopiedKey(null);
    setProcessing(true);

    try {
      const result = await api.analizarProfesiogramas(
        filesToProcess,
        empresa?.id ?? null,
        opcion.id
      );
      setAnalysis(result);
      setSelectedGesCode((prev) => {
        if (prev && result.grupos_ges.some((g) => g.codigo_ges === prev)) {
          return prev;
        }
        return result.grupos_ges[0]?.codigo_ges ?? null;
      });
      if (result.empresas_detectadas && result.empresas_detectadas.length > 0) {
        onEmpresasSynced?.(result.empresas_detectadas);
      }
      setNotice(
        `Lote de ${result.archivos_procesados.length} archivo(s) procesado en memoria: ${result.total_cargos} cargo(s), ${result.total_grupos_ges} grupo(s) GES y ${result.total_hallazgos} hallazgo(s).`
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "No se pudieron analizar los archivos de profesiograma."
      );
    } finally {
      setProcessing(false);
    }
  }

  async function handleFilesAdd(event: ChangeEvent<HTMLInputElement>) {
    const fileList = event.target.files;
    if (!fileList || fileList.length === 0) return;

    const incoming = Array.from(fileList);
    const existingKeys = new Set(queuedFiles.map(fileKey));
    const merged = [
      ...queuedFiles,
      ...incoming.filter((f) => !existingKeys.has(fileKey(f))),
    ];
    setQueuedFiles(merged);
    event.target.value = "";
    await runAnalysis(merged);
  }

  async function handleRemoveFile(targetKey: string) {
    const remaining = queuedFiles.filter((f) => fileKey(f) !== targetKey);
    setQueuedFiles(remaining);
    await runAnalysis(remaining);
  }

  async function handleCopy(key: string, text: string, label: string) {
    if (!text) return;
    const ok = await copyText(text);
    if (ok) {
      setCopiedKey(key);
      setNotice(`${label} copiado al portapapeles.`);
      setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 2400);
    } else {
      setError("No se pudo copiar al portapapeles desde este navegador.");
    }
  }

  const selectedGes = useMemo(() => {
    if (!analysis || !selectedGesCode) return null;
    return analysis.grupos_ges.find((g) => g.codigo_ges === selectedGesCode) || null;
  }, [analysis, selectedGesCode]);

  const filteredHallazgos = useMemo(() => {
    if (!analysis) return [];
    if (!hallazgoFilter) return analysis.hallazgos;
    return analysis.hallazgos.filter((h) => h.tipo === hallazgoFilter);
  }, [analysis, hallazgoFilter]);

  const tipoByFilename = useMemo(() => {
    const map = new Map<string, { tipo: string; cargos: number }>();
    for (const item of analysis?.archivos_clasificados || []) {
      map.set(item.archivo, {
        tipo: item.tipo,
        cargos: item.cargos_detectados.length,
      });
    }
    return map;
  }, [analysis]);

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
            Fases 1 a 4 · Auditoría, Agrupación GES y Matriz 15 col.
          </p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">
            Profesiogramas
          </h2>
          <p className="mt-1 text-xs text-muted">
            {empresa
              ? `Empresa activa: ${empresa.razon_social} (${empresa.nit ? `NIT ${empresa.nit}` : "NIT pendiente"})`
              : "Carga uno o varios archivos .xlsx, .xlsm, .pdf y .docx en memoria para auditar, conciliar y agrupar GES."}
          </p>
        </div>

        <label className="cursor-pointer rounded-md bg-brand px-4 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover">
          {processing
            ? "Analizando lote..."
            : queuedFiles.length > 0
            ? "Agregar más archivos"
            : "Cargar .xlsx / .xlsm / .pdf / .docx"}
          <input
            type="file"
            accept=".xlsx,.xlsm,.pdf,.docx"
            multiple
            onChange={handleFilesAdd}
            disabled={processing}
            className="hidden"
          />
        </label>
      </header>

      {/* Lote acumulativo de archivos cargados con opción de quitar individualmente */}
      {queuedFiles.length > 0 && (
        <div className="rounded-lg border border-border bg-panel p-4 shadow-card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
              Archivos en lote actual ({queuedFiles.length})
            </p>
            <span className="text-[11px] text-muted">
              Puedes agregar más archivos o quitar uno individual sin reiniciar todo
            </span>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {queuedFiles.map((file) => {
              const key = fileKey(file);
              const meta = tipoByFilename.get(file.name);
              return (
                <div
                  key={key}
                  className="inline-flex items-center gap-2 rounded-md border border-border bg-sidebar px-3 py-1.5 text-xs"
                >
                  {meta && (
                    <span className="rounded border border-brand-border bg-brand-soft px-1.5 py-0.5 font-mono text-[10px] font-semibold text-brand-accent">
                      {meta.tipo}
                    </span>
                  )}
                  <span className="font-mono text-ink">{file.name}</span>
                  {meta && meta.cargos > 0 && (
                    <span className="font-mono text-[10px] text-muted tabular-nums">
                      ({meta.cargos} cargos)
                    </span>
                  )}
                  <button
                    type="button"
                    disabled={processing}
                    onClick={() => handleRemoveFile(key)}
                    title={`Quitar ${file.name}`}
                    className="ml-1 rounded px-1.5 py-0.5 font-mono text-xs text-muted transition hover:bg-elevated hover:text-rose-300 disabled:opacity-40"
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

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
            Carga profesiogramas (.xlsx, .xlsm), matrices IPER/GTC 45 (.xlsx, .pdf) y perfiles de
            cargo (.docx, .pdf)
          </p>
          <p className="mx-auto mt-1.5 max-w-2xl text-xs text-muted">
            Procesamiento 100 % en memoria (sin ejecutar macros): soporta carga acumulativa,
            encabezados combinados/multinivel, auditoría de filas invertidas y umbrales de
            post-incapacidad (Res. 1843/2025), agrupación GES y matriz TSV de 15 columnas.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                Cargos conciliados
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-ink tabular-nums">
                {analysis.total_cargos}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                Grupos GES
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-brand-accent tabular-nums">
                {analysis.total_grupos_ges}
              </p>
            </div>
            <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-amber-300">
                Hallazgos de auditoría
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-amber-200 tabular-nums">
                {analysis.total_hallazgos}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-panel px-4 py-3.5 shadow-card">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted">
                Archivos / Pestañas
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold text-ink tabular-nums">
                {analysis.archivos_procesados.length} / {analysis.pestanas_mapeadas.length}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="rounded-lg border border-border bg-panel p-4 shadow-card lg:col-span-5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Metadata detectada en archivos
              </p>
              <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-[11px] text-muted">Razón social</dt>
                  <dd className="mt-0.5 font-medium text-ink">
                    {analysis.metadata_empresa.razon_social || "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] text-muted">NIT</dt>
                  <dd className="mt-0.5 font-mono text-ink tabular-nums">
                    {analysis.metadata_empresa.nit || "Pendiente"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] text-muted">CIIU</dt>
                  <dd className="mt-0.5 font-mono text-ink tabular-nums">
                    {analysis.metadata_empresa.ciiu || "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] text-muted">Nivel de riesgo</dt>
                  <dd className="mt-0.5 font-mono text-ink tabular-nums">
                    {analysis.metadata_empresa.nivel_riesgo || "—"}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-lg border border-border bg-panel p-4 shadow-card lg:col-span-7">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Pestañas y archivos mapeados
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {analysis.pestanas_mapeadas.map((p, idx) => (
                  <span
                    key={`${p.archivo}_${p.pestana}_${idx}`}
                    className="inline-flex items-center gap-1.5 rounded-md border border-border bg-sidebar px-2.5 py-1 text-[11px]"
                  >
                    <span className="rounded bg-brand-soft px-1.5 py-0.5 font-mono text-[10px] font-semibold text-brand-accent">
                      {p.categoria}
                    </span>
                    <span className="text-ink/90">{p.pestana}</span>
                    <span className="font-mono text-[10px] text-muted">({p.archivo})</span>
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-sidebar px-4 py-3">
              <p className="text-xs font-semibold text-ink">
                Hallazgos de auditoría y conciliación ({filteredHallazgos.length})
              </p>
              <select
                value={hallazgoFilter}
                onChange={(e) => setHallazgoFilter(e.target.value)}
                className="rounded-md border border-fieldborder bg-field px-2.5 py-1.5 text-xs text-ink outline-none focus:border-brand-accent"
              >
                <option value="">Todos los tipos</option>
                <option value="cargo_omitido">Cargos omitidos</option>
                <option value="cruce_fila">Posibles cruces / filas invertidas</option>
                <option value="soporte_faltante">Soportes faltantes</option>
                <option value="normativa_desactualizada">Normativa desactualizada</option>
              </select>
            </div>

            <div className="max-h-64 overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-2.5">Severidad</th>
                    <th className="px-4 py-2.5">Tipo</th>
                    <th className="px-4 py-2.5">Origen</th>
                    <th className="px-4 py-2.5">Detalle</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filteredHallazgos.map((h, i) => (
                    <tr key={i} className="hover:bg-elevated">
                      <td className="px-4 py-2.5">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase ${
                            h.severidad === "alta"
                              ? "border-amber-500/40 bg-amber-500/15 text-amber-200"
                              : h.severidad === "media"
                              ? "border-sky-500/30 bg-sky-500/10 text-sky-200"
                              : "border-border bg-sidebar text-muted"
                          }`}
                        >
                          {h.severidad}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-medium text-ink">
                        {TIPO_LABELS[h.tipo] || h.tipo}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-muted">
                        {h.origen}
                      </td>
                      <td className="px-4 py-2.5 text-ink/90">{h.detalle}</td>
                    </tr>
                  ))}
                  {filteredHallazgos.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-4 py-6 text-center text-muted">
                        Sin hallazgos para el filtro seleccionado.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
            <div className="border-b border-border bg-sidebar px-4 py-3">
              <p className="text-xs font-semibold text-ink">
                Agrupación GES (batería equivalente normalizada) — selecciona un grupo para ver
                su matriz de 15 columnas
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-3">GES</th>
                    <th className="px-4 py-3">Cargos agrupados</th>
                    <th className="px-4 py-3">Batería normalizada</th>
                    <th className="px-4 py-3 text-right">Ítems</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {analysis.grupos_ges.map((ges) => {
                    const active = ges.codigo_ges === selectedGesCode;
                    return (
                      <tr
                        key={ges.codigo_ges}
                        onClick={() => setSelectedGesCode(ges.codigo_ges)}
                        className={`cursor-pointer transition ${
                          active ? "bg-brand-soft" : "hover:bg-elevated"
                        }`}
                      >
                        <td className="px-4 py-3 font-mono font-semibold text-brand-accent tabular-nums">
                          {ges.codigo_ges}
                        </td>
                        <td className="px-4 py-3 text-ink">
                          <span className="font-mono text-[11px] text-muted tabular-nums">
                            [{ges.total_cargos}]{" "}
                          </span>
                          {ges.cargos.join(", ")}
                        </td>
                        <td className="px-4 py-3 text-muted">
                          {ges.bateria_examenes.join(" · ")}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-ink tabular-nums">
                          {ges.total_examenes}
                        </td>
                      </tr>
                    );
                  })}
                  {analysis.grupos_ges.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-4 py-6 text-center text-muted">
                        No se detectaron cargos con matriz de exámenes en los archivos cargados.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {selectedGes && (
            <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-sidebar px-4 py-3.5">
                <div>
                  <p className="text-xs font-semibold text-ink">
                    Matriz de 15 columnas · {selectedGes.codigo_ges} ({selectedGes.total_cargos}{" "}
                    cargo(s), {selectedGes.total_examenes} ítem(s) clínicos)
                  </p>
                  <p className="mt-0.5 text-[11px] text-muted">
                    Columnas deterministas completas con reglas de Egreso y Post-Incapacidad (&gt;=
                    30 días).
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      handleCopy(
                        `tsv_${selectedGes.codigo_ges}`,
                        selectedGes.matriz_tsv,
                        `Matriz TSV 15 col. (${selectedGes.codigo_ges})`
                      )
                    }
                    className="rounded-md bg-brand px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-brand-hover"
                  >
                    {copiedKey === `tsv_${selectedGes.codigo_ges}`
                      ? "Matriz TSV copiada"
                      : "Copiar matriz TSV (15 col.)"}
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      handleCopy(
                        `gemini_${selectedGes.codigo_ges}`,
                        selectedGes.paquete_gemini,
                        `Paquete para skill Gemini (${selectedGes.codigo_ges})`
                      )
                    }
                    className="rounded-md border border-fieldborder bg-panel px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-elevated"
                  >
                    {copiedKey === `gemini_${selectedGes.codigo_ges}`
                      ? "Paquete Gemini copiado"
                      : "Copiar paquete para skill Gemini"}
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[1400px] border-collapse text-left text-xs">
                  <thead className="sticky top-0 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
                    <tr>
                      {analysis.columnas_matriz.map((col) => (
                        <th key={col} className="whitespace-nowrap px-3 py-3">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {selectedGes.matriz_15_col.map((row, idx) => (
                      <tr key={idx} className="hover:bg-elevated">
                        {analysis.columnas_matriz.map((col) => {
                          const val = row[col] || "";
                          const isFlag =
                            col === "Ingreso" ||
                            col === "Periódico" ||
                            col === "Egreso" ||
                            col === "Post-Incapacidad";
                          return (
                            <td key={col} className="max-w-[260px] px-3 py-3 align-top text-ink/90">
                              {isFlag ? (
                                <span
                                  className={`inline-flex rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                                    val === "SI"
                                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                      : "border-border bg-sidebar text-muted"
                                  }`}
                                >
                                  {val}
                                </span>
                              ) : (
                                val || "—"
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
