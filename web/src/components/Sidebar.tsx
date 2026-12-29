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
    <aside className="fixed inset-y-0 left-0 z-20 flex w-72 flex-col border-r border-border bg-sidebar">
      <div className="border-b border-border px-6 py-5">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-brand-border bg-brand-soft text-xs font-semibold tracking-tight text-brand-accent">
            PI
          </span>
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
              PROTEGER IPS
            </p>
            <h1 className="truncate text-sm font-semibold tracking-tight text-ink">
              Gestión Clínica SG-SST
            </h1>
          </div>
        </div>
      </div>

      <div className="border-b border-border px-5 py-4">
        <label
          htmlFor="sidebar-empresa"
          className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wider text-muted"
        >
          Empresa activa
        </label>
        <select
          id="sidebar-empresa"
          value={selectedEmpresa ? String(selectedEmpresa.id) : ""}
          onChange={(e) => {
            const id = Number(e.target.value);
            const found = empresas.find((emp) => emp.id === id) || null;
            onSelectEmpresa(found);
          }}
          className="w-full rounded-md border border-fieldborder bg-field px-2.5 py-2 text-xs text-ink outline-none transition focus:border-brand-accent"
        >
          <option value="">Todas / sin seleccionar</option>
          {empresas.map((emp) => (
            <option key={emp.id} value={emp.id}>
              {emp.nit
                ? `${emp.razon_social} (${emp.nit})`
                : `${emp.razon_social} (NIT pendiente)`}
            </option>
          ))}
        </select>
        {selectedEmpresa && (
          <p className="mt-2 truncate font-mono text-[11px] text-muted tabular-nums">
            {selectedEmpresa.nit ? `NIT ${selectedEmpresa.nit}` : "NIT pendiente"}
          </p>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-4 py-5">
        <p className="px-2.5 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          Módulos operativos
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
                className={`flex w-full items-center rounded-md border px-3 py-2.5 text-left text-[13px] font-medium transition ${
                  isActive
                    ? "border-brand-border bg-brand-soft text-brand-accent"
                    : "border-transparent text-muted hover:bg-elevated hover:text-ink"
                }`}
              >
                <span className="truncate">{op.nombre}</span>
              </button>
            );
          })}
        </div>

        <p className="mt-7 px-2.5 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          Administración
        </p>
        <div className="space-y-1">
          <button
            type="button"
            onClick={() => onSelectSection({ type: "empresas" })}
            className={`flex w-full items-center justify-between rounded-md border px-3 py-2.5 text-left text-[13px] font-medium transition ${
              activeSection.type === "empresas"
                ? "border-brand-border bg-brand-soft text-brand-accent"
                : "border-transparent text-muted hover:bg-elevated hover:text-ink"
            }`}
          >
            <span>Empresas</span>
            <span className="rounded-full border border-border bg-field px-2 py-0.5 font-mono text-[11px] text-muted tabular-nums">
              {empresas.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => onSelectSection({ type: "auditoria" })}
            className={`flex w-full items-center justify-between rounded-md border px-3 py-2.5 text-left text-[13px] font-medium transition ${
              activeSection.type === "auditoria"
                ? "border-brand-border bg-brand-soft text-brand-accent"
                : "border-transparent text-muted hover:bg-elevated hover:text-ink"
            }`}
          >
            <span>Auditoría</span>
            <span className="text-[11px] font-normal text-slate-500">Bitácora</span>
          </button>
        </div>
      </nav>

      <div className="border-t border-border bg-field/50 px-5 py-4">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-ink">{user.nombre}</p>
            <p className="text-[11px] text-muted">Sesión activa</p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="rounded-md border border-fieldborder bg-panel px-2.5 py-1.5 text-xs font-medium text-muted transition hover:bg-elevated hover:text-ink"
          >
            Salir
          </button>
        </div>
      </div>
    </aside>
  );
}
