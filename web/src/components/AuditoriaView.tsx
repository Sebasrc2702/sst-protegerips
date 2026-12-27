"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, AuditoriaItem } from "@/lib/api";

export function AuditoriaView() {
  const [items, setItems] = useState<AuditoriaItem[]>([]);
  const [tablaFilter, setTablaFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAuditoria = useCallback(async (tabla: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAuditoria(tabla || undefined, 200);
      setItems(res.items);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "No se pudo consultar la bitácora de auditoría."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAuditoria(tablaFilter);
  }, [tablaFilter, loadAuditoria]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        (item.usuario_nombre || "").toLowerCase().includes(q) ||
        (item.empresa_nit || "").toLowerCase().includes(q) ||
        (item.empresa_razon_social || "").toLowerCase().includes(q) ||
        (item.opcion_nombre || "").toLowerCase().includes(q) ||
        item.tabla_afectada.toLowerCase().includes(q)
    );
  }, [items, search]);

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-teal-400">
            Trazabilidad institucional
          </p>
          <h2 className="mt-1 text-xl font-semibold text-slate-100">Auditoría</h2>
        </div>

        <button
          type="button"
          onClick={() => loadAuditoria(tablaFilter)}
          className="rounded border border-border bg-surface px-3 py-1.5 text-xs text-slate-200 transition hover:border-teal-500/60"
        >
          Actualizar
        </button>
      </header>

      {error && (
        <div className="rounded border border-rose-900/80 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="rounded-md border border-border bg-panel">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={tablaFilter}
              onChange={(e) => setTablaFilter(e.target.value)}
              className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-teal-500"
            >
              <option value="">Todas las tablas</option>
              <option value="usuarios">usuarios</option>
              <option value="empresas">empresas</option>
              <option value="opciones">opciones</option>
            </select>
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filtrar por usuario, NIT o módulo..."
              className="w-64 rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
            />
          </div>
          <span className="font-mono text-xs text-slate-400 tabular-nums">
            {filtered.length} evento(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-border bg-surface text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-2.5 font-medium">ID</th>
                <th className="px-4 py-2.5 font-medium">Tabla afectada</th>
                <th className="px-4 py-2.5 font-medium">Usuario</th>
                <th className="px-4 py-2.5 font-medium">Empresa (NIT)</th>
                <th className="px-4 py-2.5 font-medium">Opción</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    Cargando registros de auditoría...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    Sin eventos registrados para el filtro actual.
                  </td>
                </tr>
              ) : (
                filtered.map((item) => (
                  <tr key={item.id} className="hover:bg-surface/60">
                    <td className="px-4 py-2.5 font-mono text-slate-400 tabular-nums">
                      #{item.id}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-teal-300">
                        {item.tabla_afectada}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-slate-200">
                      {item.usuario_nombre || `UID ${item.usuario_id}`}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-300 tabular-nums">
                      {item.empresa_nit
                        ? `${item.empresa_nit} · ${item.empresa_razon_social || ""}`
                        : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-slate-300">
                      {item.opcion_nombre || `Opción #${item.opcion_id}`}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
