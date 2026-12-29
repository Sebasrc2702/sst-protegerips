"use client";

import { useCallback, useEffect, useState } from "react";
import { api, Empresa, Opcion, User } from "@/lib/api";
import { AuditoriaView } from "@/components/AuditoriaView";
import { DiagnosticosView } from "@/components/DiagnosticosView";
import { EmpresasView } from "@/components/EmpresasView";
import { LoginView } from "@/components/LoginView";
import { ProfesiogramasView } from "@/components/ProfesiogramasView";
import { ActiveSection, Sidebar } from "@/components/Sidebar";

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [opciones, setOpciones] = useState<Opcion[]>([]);
  const [empresas, setEmpresas] = useState<Empresa[]>([]);
  const [selectedEmpresa, setSelectedEmpresa] = useState<Empresa | null>(null);
  const [activeSection, setActiveSection] = useState<ActiveSection>({
    type: "empresas",
  });
  const [bootstrapError, setBootstrapError] = useState<string | null>(null);

  const loadWorkspaceData = useCallback(async () => {
    setBootstrapError(null);
    try {
      const [opcRes, empRes] = await Promise.all([
        api.getOpciones(),
        api.getEmpresas(),
      ]);
      setOpciones(opcRes.items);
      setEmpresas(empRes.items);
      if (opcRes.items.length > 0) {
        setActiveSection({ type: "opcion", opcion: opcRes.items[0] });
      }
      if (empRes.items.length > 0) {
        setSelectedEmpresa((prev) => prev || empRes.items[0]);
      }
    } catch {
      setBootstrapError("No se pudieron cargar las opciones y empresas del sistema.");
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then(({ user: currentUser }) => {
        if (!active) return;
        setUser(currentUser);
        return loadWorkspaceData();
      })
      .catch(() => {
        if (active) setUser(null);
      })
      .finally(() => {
        if (active) setCheckingSession(false);
      });
    return () => {
      active = false;
    };
  }, [loadWorkspaceData]);

  async function handleLoginSuccess(loggedUser: User) {
    setUser(loggedUser);
    await loadWorkspaceData();
  }

  async function handleLogout() {
    await api.logout().catch(() => undefined);
    setUser(null);
    setOpciones([]);
    setEmpresas([]);
    setSelectedEmpresa(null);
  }

  if (checkingSession) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-canvas">
        <p className="text-xs font-medium text-muted">Verificando sesión...</p>
      </main>
    );
  }

  if (!user) {
    return <LoginView onSuccess={handleLoginSuccess} />;
  }

  function renderMainContent() {
    if (activeSection.type === "empresas") {
      return (
        <EmpresasView
          empresas={empresas}
          selectedEmpresa={selectedEmpresa}
          onSelectEmpresa={(emp) => setSelectedEmpresa(emp)}
          onEmpresaUpdated={(actualizada) => {
            setEmpresas((prev) =>
              prev.map((item) => (item.id === actualizada.id ? actualizada : item))
            );
            setSelectedEmpresa((prev) =>
              prev && prev.id === actualizada.id ? actualizada : prev
            );
          }}
        />
      );
    }

    if (activeSection.type === "auditoria") {
      return <AuditoriaView />;
    }

    const op = activeSection.opcion;
    const lowerName = op.nombre.toLowerCase();
    if (
      op.ruta_archivo === "src/diagnosticos/cli.py" ||
      lowerName.includes("diagn")
    ) {
      return (
        <DiagnosticosView
          empresa={selectedEmpresa}
          opcion={op}
          onEmpresasSynced={(detectadas) => {
            setEmpresas((prev) => {
              const map = new Map<number, Empresa>();
              for (const e of detectadas) map.set(e.id, e);
              for (const e of prev) {
                if (!map.has(e.id)) map.set(e.id, e);
              }
              return Array.from(map.values());
            });
            if (detectadas.length > 0) {
              setSelectedEmpresa((prev) => prev || detectadas[0]);
            }
          }}
        />
      );
    }

    if (
      op.ruta_archivo === "src/profesiogramas/cli.py" ||
      lowerName.includes("profesiograma")
    ) {
      return (
        <ProfesiogramasView
          empresa={selectedEmpresa}
          opcion={op}
          onEmpresasSynced={(detectadas) => {
            setEmpresas((prev) => {
              const map = new Map<number, Empresa>();
              for (const e of detectadas) map.set(e.id, e);
              for (const e of prev) {
                if (!map.has(e.id)) map.set(e.id, e);
              }
              return Array.from(map.values());
            });
            if (detectadas.length > 0) {
              setSelectedEmpresa((prev) => prev || detectadas[0]);
            }
          }}
        />
      );
    }

    return (
      <section className="rounded-lg border border-border bg-panel p-6 shadow-card">
        <h2 className="text-lg font-semibold text-ink">{op.nombre}</h2>
        <p className="mt-2 text-xs text-muted">Módulo en construcción.</p>
      </section>
    );
  }

  return (
    <div className="min-h-screen bg-canvas">
      <Sidebar
        user={user}
        opciones={opciones}
        empresas={empresas}
        selectedEmpresa={selectedEmpresa}
        onSelectEmpresa={setSelectedEmpresa}
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        onLogout={handleLogout}
      />

      <main className="ml-72 min-h-screen px-8 py-7">
        <div className="mx-auto max-w-6xl space-y-6">
          {bootstrapError && (
            <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              {bootstrapError}
            </div>
          )}
          {renderMainContent()}
        </div>
      </main>
    </div>
  );
}
