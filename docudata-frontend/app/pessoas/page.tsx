"use client";
import { AvatarEditavel } from "../components/Avatar";

import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import { normalizar } from "../components/BuscaPessoa";
import { veLideranca } from "../lib/cargos";
import { Card, Chip, EmptyState, ErrorNotice, Input, PageHeader, Select } from "../components/ds";
import { ds, labelStyle, type Tone } from "../lib/ds";
import {
  listPessoas,
  alterarCargoPessoa,
  type Cargo,
  type PessoaResponse,
} from "../lib/api";

const CARGOS: { valor: Cargo; label: string; descricao: string }[] = [
  { valor: "owner", label: "Owner", descricao: "Tudo, mais a gestão dos cargos" },
  { valor: "lider", label: "Líder", descricao: "Tudo, incluindo ranking de performance" },
  { valor: "gerente", label: "Gerente", descricao: "Os projetos que gerencia, sem o ranking" },
  { valor: "operacional", label: "Operacional", descricao: "Só os projetos em que está" },
  { valor: "cto", label: "CTO", descricao: "Vê o que o líder vê, menos PTA, sem alterar nada" },
  { valor: "coo", label: "COO", descricao: "Vê como o CTO e decide quem está em Operações" },
  { valor: "operacoes", label: "Operações", descricao: "Todos os projetos e pessoas fora do PTA, sem alterar nada" },
];

const CARGO_TOM: Record<Cargo, Tone> = {
  owner: "violet",
  lider: "green",
  gerente: "amber",
  operacional: "neutral",
  cto: "violet",
  coo: "violet",
  operacoes: "neutral",
};

const COLUNAS = "minmax(0,1.4fr) minmax(0,1.6fr) 180px";

export default function PessoasPage() {
  const auth = useAuth();
  const [pessoas, setPessoas] = useState<PessoaResponse[] | null>(null);
  const [erro, setErro] = useState("");
  const [salvandoId, setSalvandoId] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Cargo | null>(null);
  const [busca, setBusca] = useState("");

  const podeVer = auth ? veLideranca(auth.cargo) : false;
  const podeEditar = auth?.cargo === "owner";

  useEffect(() => {
    if (!podeVer) return;
    listPessoas()
      .then(setPessoas)
      .catch((e: Error) => setErro(e.message));
  }, [podeVer]);

  async function handleCargo(pessoa: PessoaResponse, cargo: Cargo) {
    if (cargo === pessoa.cargo) return;
    const label = CARGOS.find((c) => c.valor === cargo)?.label ?? cargo;
    if (!confirm(`Mudar ${pessoa.nome} para ${label}?\n\nIsso altera o que essa pessoa enxerga no sistema imediatamente.`)) return;

    setSalvandoId(pessoa.id);
    setErro("");
    try {
      const atualizada = await alterarCargoPessoa(pessoa.id, cargo);
      setPessoas((prev) =>
        (prev ?? []).map((p) => (p.id === atualizada.id ? { ...p, cargo: atualizada.cargo } : p)),
      );
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao alterar o cargo");
    } finally {
      setSalvandoId(null);
    }
  }

  const filtradas = (pessoas ?? []).filter((p) => (!filtro || p.cargo === filtro) && normalizar(p.nome).includes(normalizar(busca)));

  if (auth && !podeVer) return <ErrorNotice>Acesso restrito a Líder e Owner.</ErrorNotice>;

  return (
    <>
      <PageHeader
        eyebrow="Acesso"
        title="Pessoas"
        subtitle={`Quem tem acesso ao sistema e o que cada um enxerga.${podeEditar ? " Como Owner, você pode mudar o cargo de qualquer pessoa." : " Só o Owner altera cargos."}`}
      />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}

      <div className="ds-painel-grid" style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 14 }}>
        {CARGOS.map((c) => {
          const ativo = filtro === c.valor;
          const total = pessoas?.filter((p) => p.cargo === c.valor).length;
          return (
            <button
              key={c.valor}
              type="button"
              aria-pressed={ativo}
              onClick={() => setFiltro(ativo ? null : c.valor)}
              title={ativo ? "Mostrar todos os cargos" : `Filtrar por ${c.label}`}
              style={{ all: "unset", cursor: "pointer", display: "block", borderRadius: 18, boxShadow: ativo ? "0 0 0 1px var(--ds-green-line)" : "none" }}
            >
              <Card style={ativo ? { borderColor: ds.greenLine } : undefined}>
                <div style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
                  <span style={{ display: "flex", width: "100%", justifyContent: "space-between", alignItems: "center" }}>
                    <Chip tone={CARGO_TOM[c.valor]}>{c.label}</Chip>
                    {total != null && <span style={{ fontFamily: ds.fontMono, fontSize: 13, color: ds.muted }}>{total}</span>}
                  </span>
                  <span style={{ fontSize: 13, lineHeight: 1.45, color: ds.muted }}>{c.descricao}</span>
                </div>
              </Card>
            </button>
          );
        })}
      </div>

      {!pessoas && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {pessoas && pessoas.length === 0 && <EmptyState>Nenhuma pessoa cadastrada ainda.</EmptyState>}

      {pessoas && pessoas.length > 0 && (
        <Input type="search" aria-label="Buscar pessoa pelo nome" placeholder="Buscar pelo nome"
          value={busca} onChange={(e) => setBusca(e.target.value)} style={{ maxWidth: 360, height: 44 }} />
      )}
      {pessoas && pessoas.length > 0 && filtradas.length === 0 && <EmptyState>Ninguém encontrado com essa busca.</EmptyState>}

      {filtradas.length > 0 && (
        <Card style={{ overflowX: "auto" }}>
          <div role="table" style={{ display: "flex", flexDirection: "column", minWidth: 640 }}>
            <div role="row" style={{ display: "grid", gridTemplateColumns: COLUNAS, gap: 12, padding: "10px 16px", borderBottom: `1px solid ${ds.border}` }}>
              <span role="columnheader" style={labelStyle}>Pessoa</span>
              <span role="columnheader" style={labelStyle}>Projetos</span>
              <span role="columnheader" style={labelStyle}>Cargo</span>
            </div>
            {filtradas.map((p, i) => (
              <div key={p.id} role="row" style={{ display: "grid", gridTemplateColumns: COLUNAS, gap: 12, alignItems: "center", padding: "14px 16px", borderTop: i > 0 ? `1px solid ${ds.border}` : "none" }}>
                <span role="cell" style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
                  <AvatarEditavel nome={p.nome} onErro={(m) => alert(m)} />
                  <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
                    <span style={{ fontSize: 14, fontWeight: 600, color: ds.white }}>{p.nome}</span>
                    <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted, overflow: "hidden", textOverflow: "ellipsis" }}>{p.email}</span>
                  </span>
                </span>
                <span role="cell" style={{ fontSize: 13, color: ds.text2, lineHeight: 1.45 }}>
                  {p.projetos.length > 0 ? p.projetos.join(", ") : <span style={{ color: ds.dim }}>—</span>}
                </span>
                <span role="cell">
                  {podeEditar ? (
                    <Select
                      aria-label={`Cargo de ${p.nome}`}
                      value={p.cargo}
                      disabled={salvandoId === p.id}
                      onChange={(e) => handleCargo(p, e.target.value as Cargo)}
                      style={{ height: 36, fontSize: 13, opacity: salvandoId === p.id ? 0.5 : 1 }}
                    >
                      {CARGOS.map((c) => <option key={c.valor} value={c.valor}>{c.label}</option>)}
                    </Select>
                  ) : (
                    <Chip tone={CARGO_TOM[p.cargo]}>{CARGOS.find((c) => c.valor === p.cargo)?.label ?? p.cargo}</Chip>
                  )}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {podeEditar && (
        <p style={{ margin: 0, fontSize: 12.5, color: ds.muted, lineHeight: 1.6, maxWidth: 760 }}>
          Você não consegue mudar o próprio cargo: rebaixar a si mesmo tiraria seu acesso a
          esta tela e não teria como ser desfeito por aqui. Se precisar sair, promova outra
          pessoa a Owner antes. Toda troca de cargo fica registrada.
        </p>
      )}
    </>
  );
}
