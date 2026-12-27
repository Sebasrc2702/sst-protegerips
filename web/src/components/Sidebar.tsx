"use client";

import { Empresa, Opcion, User } from "@/lib/api";

export type ActiveSection =
  | { type: "opcion"; opcion: Opcion }
  | { type: "empresas" }
  | { type: "auditoria" };

interface SidebarProps {
  user: User;
  opciones: Opcion[];
  empresas: Empresa[];
  selectedEmpresa: Empresa | null;
  onSelectEmpresa: (empresa: Empresa | null) => void;
  activeSection: ActiveSection;
  onSelectSection: (section: ActiveSection) => void;
  onLogout: () => void;
}

export function Sidebar({
  user,
  opciones,
  empresas,
  selectedEmpresa,
  onSelectEmpresa,
  activeSection,
  onSelectSection,
  onLogout,
}: SidebarProps) {
  return (
    <aside className="fixed inset-y-0 left-0 z-20 flex w-72 flex-col border-r border-border bg-panel">
      <div className="border-b border-border px-5 py-4">
        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-teal-400">
          PROTEGER IPS · SG-SST
        </p>
        <h1 className="mt-0.5 text-base font-semibold tracking-tight text-slate-100">
          sst-protegerips
        </h1>
      </div>

      <div className="border-b border-border px-5 py-4">
        <label
          htmlFor="sidebar-empresa"
          className="mb-1.5 block text-[11px] font-medium uppercase tracking-wider text-slate-400"
        >
          Empresa activa (NIT)
        </label>
        <select
          id="sidebar-empresa"
          value={selectedEmpresa ? String(selectedEmpresa.id) : ""}
          onChange={(e) => {
            const id = Number(e.target.value);
            const found = empresas.find((emp) => emp.id === id) || null;
            onSelectEmpresa(found);
          }}
          className="w-full rounded border border-border bg-surface px-2.5 py-2 text-xs text-slate-100 outline-none focus:border-teal-500"
        >
          <option value="">Sin empresa seleccionada</option>
          {empresas.map((emp) => (
            <option key={emp.id} value={emp.id}>
              {emp.nit} · {emp.razon_social}
            </option>
          ))}
        </select>
        {selectedEmpresa && (
          <p className="mt-2 truncate font-mono text-[11px] text-teal-300 tabular-nums">
            NIT {selectedEmpresa.nit}
          </p>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <p className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          Módulos activos
        </p>
        <div className="space-y-1">
          {opciones.map((op) => {
            const isActive =
              activeSection.type === "opcion" && activeSection.opcion.id === op.id;
            return (
              <button
                key={op.id}
                type="button"
                onClick={() => onSelectSection({ type: "opcion", opcion: op })}
                className={`flex w-full flex-col rounded border px-3 py-2 text-left text-xs transition ${
                  isActive
                    ? "border-teal-500/60 bg-teal-950/40 text-teal-200"
                    : "border-transparent text-slate-300 hover:border-border hover:bg-surface"
                }`}
              >
                <span className="font-medium">{op.nombre}</span>
                <span className="mt-0.5 truncate font-mono text-[10px] text-slate-500">
                  {op.ruta_archivo}
                </span>
              </button>
            );
          })}
        </div>

        <p className="mt-6 px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          Administración
        </p>
        <div className="space-y-1">
          <button
            type="button"
            onClick={() => onSelectSection({ type: "empresas" })}
            className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left text-xs transition ${
              activeSection.type === "empresas"
                ? "border-teal-500/60 bg-teal-950/40 text-teal-200"
                : "border-transparent text-slate-300 hover:border-border hover:bg-surface"
            }`}
          >
            <span className="font-medium">Empresas (NIT)</span>
            <span className="font-mono text-[11px] text-slate-400 tabular-nums">
              {empresas.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => onSelectSection({ type: "auditoria" })}
            className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left text-xs transition ${
              activeSection.type === "auditoria"
                ? "border-teal-500/60 bg-teal-950/40 text-teal-200"
                : "border-transparent text-slate-300 hover:border-border hover:bg-surface"
            }`}
          >
            <span className="font-medium">Auditoría</span>
            <span className="text-[10px] uppercase tracking-wider text-slate-500">
              Bitácora
            </span>
          </button>
        </div>
      </nav>

      <div className="border-t border-border px-5 py-3">
        <div className="flex items-center justify-between">
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-slate-200">{user.nombre}</p>
            <p className="font-mono text-[10px] text-slate-500 tabular-nums">
              UID #{user.id}
            </p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="rounded border border-border bg-surface px-2.5 py-1 text-xs text-slate-300 transition hover:border-rose-800 hover:text-rose-200"
          >
            Salir
          </button>
        </div>
      </div>
    </aside>
  );
}
