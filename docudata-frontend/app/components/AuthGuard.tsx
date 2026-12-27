"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getMe, type MeResponse } from "../lib/api";
import { ehObservador } from "../lib/cargos";
import AppShell from "./shell/AppShell";
import { FotosProvider } from "./Avatar";
import { AvisoConquistasProvider } from "./conquistas/AvisoConquista";

// Rotas que quem está deslogado precisa abrir — inclui o fluxo de senha,
// senão o guard manda de volta pro /login e o link parece não fazer nada.
const PUBLIC_PATHS = new Set(["/login", "/cadastro", "/esqueci-senha", "/redefinir-senha"]);

const AuthContext = createContext<MeResponse | null>(null);

export function useAuth(): MeResponse | null {
  return useContext(AuthContext);
}

/** CTO, COO e Operações veem as telas sem os controles de alteração. */
export function useSomenteLeitura(): boolean {
  return ehObservador(useContext(AuthContext)?.cargo);
}

/** Dentro de um projeto, o cargo efetivo é o papel da pessoa nele (gerente só onde está vinculado). */
export function PapelNoProjeto({ papel, children }: { papel: MeResponse["cargo"]; children: React.ReactNode }) {
  const auth = useAuth();
  const valor = auth ? { ...auth, cargo: papel } : auth;
  return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>;
}

export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [pessoa, setPessoa] = useState<MeResponse | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (PUBLIC_PATHS.has(pathname)) {
      setChecked(true);
      return;
    }
    getMe()
      .then((me) => {
        setPessoa(me);
        setChecked(true);
      })
      .catch(() => {
        router.replace(`/login?voltar=${encodeURIComponent(window.location.pathname + window.location.search)}`);
      });
  }, [pathname, router]);

  if (PUBLIC_PATHS.has(pathname)) {
    return <>{children}</>;
  }

  if (!checked) {
    return null;
  }

  return (
    <AuthContext.Provider value={pessoa}>
      {pessoa ? <FotosProvider><AvisoConquistasProvider email={pessoa.email}><AppShell pessoa={pessoa}>{children}</AppShell></AvisoConquistasProvider></FotosProvider> : children}
    </AuthContext.Provider>
  );
}
