"use client";

import { useEffect, useState } from "react";
import { api, ApiError, ProfesiogramasEstado } from "@/lib/api";

export function ProfesiogramasView() {
  const [estado, setEstado] = useState<ProfesiogramasEstado | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getProfesiogramasEstado()
      .then((res) => {
        if (active) setEstado(res);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiError
              ? err.message
              : "No se pudo consultar el estado del módulo."
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section className="space-y-6">
      <header className="border-b border-border pb-4">
        <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-teal-400">
          Perfiles ocupacionales por cargo
        </p>
        <h2 className="mt-1 text-xl font-semibold text-slate-100">Profesiogramas</h2>
      </header>

      {error ? (
        <div className="rounded border border-rose-900/80 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      ) : (
        <div className="rounded-md border border-border bg-panel p-6">
          <div className="inline-flex items-center gap-2 rounded border border-amber-800/70 bg-amber-950/40 px-2.5 py-1 text-xs font-medium text-amber-200">
            {estado?.mensaje || "Módulo en construcción"}
          </div>
          <p className="mt-4 text-xs text-slate-400">
            Alcance técnico conectado al servicio de backend (`api/app/services/profesiogramas_service.py`):
          </p>
          <ul className="mt-3 space-y-2 text-xs text-slate-300">
            {(estado?.alcance || []).map((item) => (
              <li
                key={item}
                className="rounded border border-border bg-surface px-3 py-2"
              >
                {item}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
