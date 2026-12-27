"use client";

import { FormEvent, useMemo, useState } from "react";
import { api, ApiError, Empresa } from "@/lib/api";

interface EmpresasViewProps {
  empresas: Empresa[];
  selectedEmpresa: Empresa | null;
  onSelectEmpresa: (empresa: Empresa) => void;
  onEmpresaCreated: (empresa: Empresa) => void;
}

export function EmpresasView({
  empresas,
  selectedEmpresa,
  onSelectEmpresa,
  onEmpresaCreated,
}: EmpresasViewProps) {
  const [filter, setFilter] = useState("");
  const [nit, setNit] = useState("");
  const [razonSocial, setRazonSocial] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return empresas;
    return empresas.filter(
      (e) =>
        e.nit.toLowerCase().includes(q) ||
        e.razon_social.toLowerCase().includes(q)
    );
  }, [empresas, filter]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);

    if (!nit.trim() || !razonSocial.trim()) {
      setError("El NIT y la razón social son obligatorios.");
      return;
    }

    setSubmitting(true);
    try {
      const { empresa } = await api.createEmpresa(nit.trim(), razonSocial.trim());
      onEmpresaCreated(empresa);
      setNit("");
      setRazonSocial("");
      setNotice(`Empresa ${empresa.razon_social} (${empresa.nit}) registrada y auditada.`);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "No se pudo registrar la empresa."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="space-y-6">
      <header className="border-b border-border pb-4">
        <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-teal-400">
          Catálogo maestro por NIT
        </p>
        <h2 className="mt-1 text-xl font-semibold text-slate-100">Empresas</h2>
      </header>

      <form
        onSubmit={handleCreate}
        className="grid grid-cols-1 gap-3 rounded-md border border-border bg-panel p-4 md:grid-cols-12"
      >
        <div className="md:col-span-3">
          <label className="mb-1 block text-[11px] uppercase tracking-wider text-slate-400">
            NIT
          </label>
          <input
            type="text"
            value={nit}
            onChange={(e) => setNit(e.target.value)}
            placeholder="900123456-7"
            className="w-full rounded border border-border bg-surface px-3 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
          />
        </div>
        <div className="md:col-span-6">
          <label className="mb-1 block text-[11px] uppercase tracking-wider text-slate-400">
            Razón social
          </label>
          <input
            type="text"
            value={razonSocial}
            onChange={(e) => setRazonSocial(e.target.value)}
            placeholder="Nombre legal de la empresa cliente"
            className="w-full rounded border border-border bg-surface px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
          />
        </div>
        <div className="flex items-end md:col-span-3">
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded border border-teal-500/60 bg-teal-600/90 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-teal-600 disabled:opacity-50"
          >
            {submitting ? "Registrando..." : "Registrar empresa"}
          </button>
        </div>
      </form>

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

      <div className="rounded-md border border-border bg-panel">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filtrar por NIT o razón social..."
            className="w-72 rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
          />
          <span className="font-mono text-xs text-slate-400 tabular-nums">
            {filtered.length} registro(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-border bg-surface text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-2.5 font-medium">ID</th>
                <th className="px-4 py-2.5 font-medium">NIT</th>
                <th className="px-4 py-2.5 font-medium">Razón social</th>
                <th className="px-4 py-2.5 font-medium">Creado</th>
                <th className="px-4 py-2.5 text-right font-medium">Acción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filtered.map((emp) => {
                const isSelected = selectedEmpresa?.id === emp.id;
                return (
                  <tr key={emp.id} className="hover:bg-surface/60">
                    <td className="px-4 py-2.5 font-mono text-slate-400 tabular-nums">
                      {emp.id}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-200 tabular-nums">
                      {emp.nit}
                    </td>
                    <td className="px-4 py-2.5 text-slate-100">{emp.razon_social}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-400 tabular-nums">
                      {new Date(emp.creado_en).toLocaleDateString("es-CO")}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => onSelectEmpresa(emp)}
                        className={`rounded border px-2.5 py-1 text-[11px] transition ${
                          isSelected
                            ? "border-teal-500/70 bg-teal-950/50 text-teal-200"
                            : "border-border bg-surface text-slate-300 hover:border-teal-500/60"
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
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    No hay empresas registradas que coincidan con el filtro.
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
