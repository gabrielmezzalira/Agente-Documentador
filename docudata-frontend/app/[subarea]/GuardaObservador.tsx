"use client";

import { useParams, usePathname } from "next/navigation";
import { useSomenteLeitura } from "../components/AuthGuard";
import { ErrorNotice } from "../components/ds";

/** Quem só observa não entra na PTA nem na tela de novo projeto, mesmo pelo endereço. */
export default function GuardaObservador({ children }: { children: React.ReactNode }) {
  const { subarea } = useParams<{ subarea: string }>();
  const pathname = usePathname();
  const somenteLeitura = useSomenteLeitura();
  if (somenteLeitura && (subarea === "pta" || pathname.endsWith("/projects/new"))) {
    return <ErrorNotice>Você não tem acesso a esta tela.</ErrorNotice>;
  }
  return <>{children}</>;
}
