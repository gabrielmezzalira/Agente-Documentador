"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useAuth } from "../components/AuthGuard";
import { EmptyState } from "../components/ds";
import { podeAcessarCs } from "../components/shell/navItems";

/**
 * Área de CS: só líder e owner. Esta checagem só evita uma tela quebrada;
 * quem barra de verdade é o backend, que exige líder nas rotas que a área usa.
 */
export default function CsLayout({ children }: { children: ReactNode }) {
  const auth = useAuth();
  if (!auth) return null;
  if (!podeAcessarCs(auth.cargo)) {
    return (
      <EmptyState>
        A área de CS é restrita a líderes. <Link href="/">Voltar ao início</Link>
      </EmptyState>
    );
  }
  return <>{children}</>;
}
