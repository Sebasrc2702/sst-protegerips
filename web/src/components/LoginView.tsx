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
      <div className="w-full max-w-md rounded-md border border-border bg-panel p-8">
        <div className="mb-6 border-b border-border pb-4">
          <p className="text-[11px] font-medium uppercase tracking-[0.16em] text-teal-400">
            PROTEGER IPS · MEDICINA LABORAL
          </p>
          <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-100">
            sst-protegerips
          </h1>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="login-usuario"
              className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Usuario
            </label>
            <input
              id="login-usuario"
              type="text"
              autoComplete="username"
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              placeholder="Ej. admin"
              className="w-full rounded border border-border bg-surface px-3 py-2 text-sm text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400"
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
              className="w-full rounded border border-border bg-surface px-3 py-2 text-sm text-slate-100 placeholder-slate-500 outline-none focus:border-teal-500"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded border border-rose-900/80 bg-rose-950/40 px-3 py-2 text-xs text-rose-200"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded border border-teal-500/60 bg-teal-600/90 px-4 py-2 text-sm font-medium text-white transition hover:bg-teal-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Validando acceso..." : "Ingresar al panel"}
          </button>
        </form>
      </div>
    </main>
  );
}
