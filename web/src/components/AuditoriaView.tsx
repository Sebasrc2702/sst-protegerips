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
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
            Trazabilidad institucional
          </p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">
            Auditoría
          </h2>
        </div>

        <button
          type="button"
          onClick={() => loadAuditoria(tablaFilter)}
          className="rounded-md border border-fieldborder bg-panel px-3.5 py-2 text-xs font-medium text-ink shadow-card transition hover:bg-elevated"
        >
          Actualizar
        </button>
      </header>

      {error && (
        <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-border bg-panel shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-sidebar px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={tablaFilter}
              onChange={(e) => setTablaFilter(e.target.value)}
              className="rounded-md border border-fieldborder bg-field px-2.5 py-1.5 text-xs text-ink outline-none focus:border-brand-accent"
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
              className="w-64 rounded-md border border-fieldborder bg-field px-3 py-1.5 text-xs text-ink placeholder-slate-500 outline-none focus:border-brand-accent"
            />
          </div>
          <span className="font-mono text-xs text-muted tabular-nums">
            {filtered.length} evento(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 border-b border-border bg-sidebar text-[11px] font-semibold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">Tabla afectada</th>
                <th className="px-4 py-3">Usuario</th>
                <th className="px-4 py-3">Empresa (NIT)</th>
                <th className="px-4 py-3">Módulo</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-muted">
                    Cargando registros de auditoría...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-muted">
                    Sin eventos registrados para el filtro actual.
                  </td>
                </tr>
              ) : (
                filtered.map((item) => (
                  <tr key={item.id} className="transition hover:bg-elevated">
                    <td className="px-4 py-3 font-mono text-muted tabular-nums">
                      #{item.id}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex rounded-full border border-border bg-sidebar px-2.5 py-0.5 font-mono text-[11px] text-ink/90">
                        {item.tabla_afectada}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-ink">
                      {item.usuario_nombre || `Usuario #${item.usuario_id}`}
                    </td>
                    <td className="px-4 py-3 text-ink/90">
                      {item.empresa_nit ? (
                        <span>
                          <span className="font-mono tabular-nums">{item.empresa_nit}</span> ·{" "}
                          {item.empresa_razon_social || ""}
                        </span>
                      ) : item.empresa_razon_social ? (
                        <span>
                          {item.empresa_razon_social}{" "}
                          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-200">
                            NIT pendiente
                          </span>
                        </span>
                      ) : (
                        <span className="text-slate-500">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {item.opcion_nombre || `Módulo #${item.opcion_id}`}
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
