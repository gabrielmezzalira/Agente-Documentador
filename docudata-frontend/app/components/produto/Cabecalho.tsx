"use client";
// Cabeçalho do projeto de Produto, desenhado nos espaços que o page.tsx reserva no
// topo da tela (portais): nome da sprint no selo, "Decisor · Ponto focal" na linha do
// cliente, depois do "Ver descrição". Os links do projeto ficam na aba Links.
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { produtoApi, type ProdutoVisao } from "../../lib/api";
import { CampoEditavel, useEdicao } from "./edicao";
import { SLOT_PESSOAS, SLOT_SPRINT } from "./perfil";
import { APreencher } from "./ui";

const forte: CSSProperties = { color: "var(--ds-text-2)", fontWeight: 600 };
const separador = <span aria-hidden style={{ color: "var(--ds-dim)" }}>·</span>;

function Portal({ id, children }: { id: string; children: ReactNode }) {
  const [alvo, setAlvo] = useState<HTMLElement | null>(null);
  // Sem dependências: o espaço pode aparecer depois (o selo da sprint só existe com sprint iniciada).
  useEffect(() => {
    const el = document.getElementById(id);
    if (el !== alvo) setAlvo(el);
  });
  return alvo ? createPortal(children, alvo) : null;
}

/** "Ponto focal" com um nome; "Pontos focais" com vários (vírgula ou "e"). */
export function rotuloPontosFocais(valor: string | null | undefined): string {
  return valor && /,|\se\s/.test(valor) ? "Pontos focais" : "Ponto focal";
}

function Pessoas({ visao }: { visao: ProdutoVisao }) {
  const { projectId } = useEdicao();
  const p = visao.projeto;
  return (
    <>
      {separador}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        Decisor{" "}
        {p.decisor_ativo
          ? <CampoEditavel rotulo="decisor" valor={p.decisor} largura={200} mostrar={<b style={forte}>{p.decisor}</b>}
              onSalvar={(v) => produtoApi.projeto(projectId, { decisor: v })} />
          : <APreencher />}
      </span>
      {separador}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        {rotuloPontosFocais(p.pontos_focais)}{" "}
        <CampoEditavel rotulo="pontos focais" valor={p.pontos_focais} largura={280} mostrar={<b style={forte}>{p.pontos_focais}</b>}
          onSalvar={(v) => produtoApi.projeto(projectId, { pontos_focais: v })} />
      </span>
    </>
  );
}

export default function Cabecalho({ visao, sprintNumero }: { visao: ProdutoVisao; sprintNumero: number | null }) {
  const nome = sprintNumero != null ? visao.sprints.find((s) => s.numero === sprintNumero)?.nome : null;
  return (
    <>
      {nome && <Portal id={SLOT_SPRINT}><span> · {nome}</span></Portal>}
      <Portal id={SLOT_PESSOAS}><Pessoas visao={visao} /></Portal>
    </>
  );
}
