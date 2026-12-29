"use client";

import { FormEvent, useState } from "react";
import { api, ApiError, User } from "@/lib/api";

interface LoginViewProps {
  onSuccess: (user: User) => void;
}

export function LoginView({ onSuccess }: LoginViewProps) {
  const [nombre, setNombre] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);

    if (!nombre.trim() || !password) {
      setError("Ingresa tu usuario y contraseña.");
      return;
    }

    setLoading(true);
    try {
      const { user } = await api.login(nombre.trim(), password);
      onSuccess(user);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudo iniciar sesión. Intenta nuevamente.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-md rounded-lg border border-border bg-panel p-8 shadow-card">
        <div className="mb-6 border-b border-border pb-5">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-md border border-brand-border bg-brand-soft text-xs font-semibold tracking-tight text-brand-accent">
              PI
            </span>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-accent">
                PROTEGER IPS · MEDICINA LABORAL
              </p>
              <h1 className="text-lg font-semibold tracking-tight text-ink">
                Gestión Clínica SG-SST
              </h1>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="login-usuario"
              className="mb-1.5 block text-xs font-medium text-muted"
            >
              Usuario
            </label>
            <input
              id="login-usuario"
              type="text"
              autoComplete="username"
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              placeholder="Ingresa tu usuario"
              className="w-full rounded-md border border-fieldborder bg-field px-3 py-2 text-sm text-ink placeholder-slate-500 outline-none transition focus:border-brand-accent"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="mb-1.5 block text-xs font-medium text-muted"
            >
              Contraseña
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full rounded-md border border-fieldborder bg-field px-3 py-2 text-sm text-ink placeholder-slate-500 outline-none transition focus:border-brand-accent"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-md bg-brand px-4 py-2.5 text-sm font-medium text-ink shadow-card transition hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Validando acceso..." : "Ingresar al panel"}
          </button>
        </form>
      </div>
    </main>
  );
}
