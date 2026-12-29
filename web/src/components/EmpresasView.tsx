"use client";

import { useMemo, useState } from "react";
import { api, ApiError, Empresa } from "@/lib/api";

interface EmpresasViewProps {
  empresas: Empresa[];
  selectedEmpresa: Empresa | null;
  onSelectEmpresa: (empresa: Empresa) => void;
  onEmpresaUpdated: (empresa: Empresa) => void;
}

export function EmpresasView({
  empresas,
  selectedEmpresa,
  onSelectEmpresa,
  onEmpresaUpdated,
}: EmpresasViewProps) {
  const [filter, setFilter] = useState("");
  const [nitDrafts, setNitDrafts] = useState<Record<number, string>>({});
  const [savingId, setSavingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return empresas;
    return empresas.filter(
      (e) =>
        (e.nit || "").toLowerCase().includes(q) ||
        e.razon_social.toLowerCase().includes(q)
    );
  }, [empresas, filter]);

  async function handleSaveNit(empresaId: number) {
    const draft = (nitDrafts[empresaId] || "").trim();
    if (!draft) {
      setError("Ingresa un NIT válido antes de guardar.");
      return;
    }

    setError(null);
    setNotice(null);
    setSavingId(empresaId);
    try {
      const { empresa } = await api.updateEmpresaNit(empresaId, draft);
      onEmpresaUpdated(empresa);
      setNitDrafts((prev) => {
        const next = { ...prev };
        delete next[empresaId];
        return next;
      });
      setNotice(`NIT ${empresa.nit} guardado para ${empresa.razon_social}.`);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "No se pudo actualizar el NIT."
      );
    } finally {
      setSavingId(null);
    }
  }

  return (
    <section className="space-y-6">
      <header className="border-b border-border pb-4">
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
          Historial automático desde sábanas cargadas
        </p>
        <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">
          Empresas
        </h2>
      </header>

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

      <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-sidebar px-4 py-3">
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Buscar por NIT o razón social..."
            className="w-72 rounded-md border border-fieldborder bg-field px-3 py-1.5 text-xs text-ink placeholder-slate-500 outline-none focus:border-brand-accent"
          />
          <span className="font-mono text-xs text-muted tabular-nums">
            {filtered.length} registro(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">NIT</th>
                <th className="px-4 py-3">Razón social</th>
                <th className="px-4 py-3">Registrada</th>
                <th className="px-4 py-3 text-right">Acción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filtered.map((emp) => {
                const isSelected = selectedEmpresa?.id === emp.id;
                const isSaving = savingId === emp.id;
                return (
                  <tr key={emp.id} className="transition hover:bg-elevated">
                    <td className="px-4 py-3 font-mono text-muted tabular-nums">
                      {emp.id}
                    </td>
                    <td className="px-4 py-3 font-mono text-ink tabular-nums">
                      {emp.nit ? (
                        emp.nit
                      ) : (
                        <div className="flex items-center gap-1.5">
                          <input
                            type="text"
                            value={nitDrafts[emp.id] || ""}
                            onChange={(e) =>
                              setNitDrafts((prev) => ({
                                ...prev,
                                [emp.id]: e.target.value,
                              }))
                            }
                            onKeyDown={(e) => {
                              if (e.key === "Enter") {
                                e.preventDefault();
                                handleSaveNit(emp.id);
                              }
                            }}
                            placeholder="NIT pendiente..."
                            className="w-36 rounded-md border border-fieldborder bg-field px-2.5 py-1 font-mono text-[11px] text-ink placeholder-amber-300/60 outline-none focus:border-brand-accent"
                          />
                          <button
                            type="button"
                            disabled={isSaving}
                            onClick={() => handleSaveNit(emp.id)}
                            className="rounded-md bg-brand px-2.5 py-1 text-[11px] font-medium text-ink transition hover:bg-brand-hover disabled:opacity-50"
                          >
                            {isSaving ? "..." : "Guardar"}
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 font-medium text-ink">
                      {emp.razon_social}
                    </td>
                    <td className="px-4 py-3 font-mono text-muted tabular-nums">
                      {new Date(emp.creado_en).toLocaleDateString("es-CO")}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => onSelectEmpresa(emp)}
                        className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                          isSelected
                            ? "border-brand-border bg-brand-soft text-brand-accent"
                            : "border-fieldborder bg-sidebar text-muted hover:bg-elevated hover:text-ink"
                        }`}
                      >
                        {isSelected ? "Activa" : "Seleccionar"}
                      </button>
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-muted">
                    Aún no hay empresas en el historial. Carga una sábana `.xlsx` en Diagnósticos
                    para registrarlas automáticamente.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
