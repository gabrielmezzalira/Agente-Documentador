"use client";

import Link from "next/link";
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { STATUS_INFO, TOM_STATUS } from "../../components/acompanhamento/visual";
import { Chip, EmptyState, ErrorNotice, PageHeader } from "../../components/ds";
import Icon from "../../components/shell/Icon";
import { getCsContatos, type CsContato, type Project } from "../../lib/api";
import { EtiquetaContato } from "../contato";
import { cardStyle, ds, labelStyle } from "../../lib/ds";
import { SUBAREA_LABEL, rotuloSprint, useCarteira, type Conta, type ProjetoAtual } from "../useCarteira";

const mono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums" };
const linha: CSSProperties = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 20px", padding: "14px 10px", margin: "0 -10px", borderRadius: 10, color: "inherit" };

function pct(v: number | null): string {
  return v == null ? "—" : `${Math.round(v)}%`;
}

function dataBr(iso?: string | null): string | null {
  if (!iso) return null;
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

/** A linha inteira abre a visão de CS do projeto; de lá, "Abrir no DocuData" leva ao projeto na subárea. */
function CardProjeto({ id, children }: { id: string; children: ReactNode }) {
  return (
    <li style={{ borderTop: `1px solid ${ds.border}` }}>
      <Link href={`/cs/projetos/${id}`} className="cs-card-projeto" style={linha}>
        {children}
        <span aria-hidden="true" style={{ color: ds.green, fontSize: 14, fontWeight: 600, whiteSpace: "nowrap" }}>Ver projeto →</span>
      </Link>
    </li>
  );
}

function NomeProjeto({ nome, detalhe }: { nome: string; detalhe: string }) {
  return (
    <div style={{ flex: "1 1 260px", minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontWeight: 600, color: ds.white }}>{nome}</span>
      <span style={{ fontSize: 13, color: ds.muted }}>{detalhe}</span>
    </div>
  );
}

/** null enquanto carrega (ou se falhar): aí não se mostra "Sem registro" sem saber. */
type Contatos = Record<string, CsContato> | null;

function LinhaAtual({ p, contatos }: { p: ProjetoAtual; contatos: Contatos }) {
  return (
    <CardProjeto id={p.id}>
      <NomeProjeto nome={p.nome ?? "Projeto sem nome"} detalhe={`${SUBAREA_LABEL[p.subarea]} · ${p.gerente ? `Gerente ${p.gerente}` : "Sem gerente"}`} />
      <Chip tone={TOM_STATUS[p.status]} dot>{STATUS_INFO[p.status].nome}</Chip>
      {contatos && <EtiquetaContato contato={contatos[p.id]} />}
      <span style={{ ...mono, fontSize: 13, color: ds.text2, minWidth: 120 }}>{rotuloSprint(p)}</span>
      <span style={{ fontSize: 13, color: ds.muted, minWidth: 170 }}>
        Escopo <b style={{ ...mono, color: ds.text }}>{pct(p.pct_escopo)}</b> · Prazo <b style={{ ...mono, color: ds.text }}>{pct(p.pct_prazo)}</b>
      </span>
    </CardProjeto>
  );
}

function LinhaHistorico({ p }: { p: Project }) {
  const inicio = dataBr(p.data_inicio);
  const fim = dataBr(p.data_fim_contratada);
  const periodo = inicio && fim ? `${inicio} a ${fim}` : fim ? `até ${fim}` : "datas do contrato não cadastradas";
  return (
    <CardProjeto id={p.id}>
      <NomeProjeto nome={p.name} detalhe={`${SUBAREA_LABEL[p.subarea]} · ${p.gerente_nome ? `Gerente ${p.gerente_nome}` : "Sem gerente"}`} />
      <Chip tone="neutral">Entregue</Chip>
      <span style={{ ...mono, fontSize: 13, color: ds.text2, minWidth: 300 }}>{periodo}</span>
    </CardProjeto>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div style={{ marginTop: 14 }}>
      <span style={{ ...labelStyle, fontSize: 12 }}>{titulo}</span>
      <ul style={{ listStyle: "none", margin: "6px 0 0", padding: 0 }}>{children}</ul>
    </div>
  );
}

function resumo(c: Conta): string {
  const partes: string[] = [];
  if (c.atuais.length) partes.push(`${c.atuais.length} ${c.atuais.length === 1 ? "projeto atual" : "projetos atuais"}`);
  if (c.historico.length) partes.push(`${c.historico.length} ${c.historico.length === 1 ? "entregue" : "entregues"}`);
  partes.push(c.subareas.map((s) => SUBAREA_LABEL[s]).join(", "));
  return partes.join(" · ");
}

function maisRecente(conta: Conta, contatos: Record<string, CsContato>): CsContato | undefined {
  return conta.atuais
    .map((p) => contatos[p.id])
    .filter(Boolean)
    .sort((a, b) => b.data.localeCompare(a.data))[0];
}

function CartaoConta({ conta, contatos, aberta, onAlternar }: { conta: Conta; contatos: Contatos; aberta: boolean; onAlternar: () => void }) {
  const idLista = `conta-${conta.chave.replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <section style={{ ...cardStyle, padding: "18px 22px" }}>
      <button
        type="button"
        onClick={onAlternar}
        aria-expanded={aberta}
        aria-controls={idLista}
        style={{ all: "unset", cursor: "pointer", width: "100%", display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 16px", minHeight: 44 }}
      >
        <span style={{ flex: "1 1 240px", display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <span style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>{conta.nome}</span>
          <span style={{ fontSize: 13, color: ds.muted }}>{resumo(conta)}</span>
        </span>
        {/* Visível sem abrir a conta: uma etiqueta só, do contato mais recente entre os projetos em andamento. */}
        {contatos && conta.atuais.length > 0 && <EtiquetaContato contato={maisRecente(conta, contatos)} />}
        {conta.status ? (
          <Chip tone={TOM_STATUS[conta.status]} dot>{STATUS_INFO[conta.status].nome}</Chip>
        ) : (
          <Chip tone="neutral">Sem projeto atual</Chip>
        )}
        <Icon name="chev" size={16} style={{ color: ds.muted, transform: aberta ? "rotate(90deg)" : "none", transition: "transform 0.15s" }} />
      </button>
      {aberta && (
        <div id={idLista}>
          {conta.atuais.length > 0 && (
            <Bloco titulo="Projetos atuais">{conta.atuais.map((p) => <LinhaAtual key={p.id} p={p} contatos={contatos} />)}</Bloco>
          )}
          {conta.historico.length > 0 && (
            <Bloco titulo="Histórico">{conta.historico.map((p) => <LinhaHistorico key={p.id} p={p} />)}</Bloco>
          )}
        </div>
      )}
    </section>
  );
}

export default function CarteiraPage() {
  const { contas, erro, falhas } = useCarteira();
  const [abertas, setAbertas] = useState<Set<string>>(new Set());
  const [contatos, setContatos] = useState<Contatos>(null);
  const [erroContatos, setErroContatos] = useState<string | null>(null);

  useEffect(() => {
    let ativo = true;
    getCsContatos()
      .then((x) => { if (ativo) setContatos(x); })
      .catch((e: Error) => { if (ativo) setErroContatos(e.message); });
    return () => { ativo = false; };
  }, []);

  function alternar(chave: string) {
    setAbertas((atual) => {
      const nova = new Set(atual);
      if (nova.has(chave)) nova.delete(chave);
      else nova.add(chave);
      return nova;
    });
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader
        eyebrow="CS"
        title="Carteira"
        subtitle="Clientes de Tech e Produto. A saúde geral de cada conta é a do projeto atual em pior situação; abra a conta para ver cada projeto, os atuais e os já entregues."
      />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {erroContatos && <ErrorNotice>{erroContatos}</ErrorNotice>}
      {!erro && falhas.length > 0 && (
        <ErrorNotice>Não foi possível carregar {falhas.map((s) => SUBAREA_LABEL[s]).join(" e ")}. A outra subárea aparece abaixo.</ErrorNotice>
      )}

      {contas === null && !erro && <EmptyState>Carregando a carteira…</EmptyState>}
      {contas !== null && !erro && contas.length === 0 && <EmptyState>Nenhum cliente cadastrado em Tech ou Produto.</EmptyState>}

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {(contas ?? []).map((c) => (
          <CartaoConta key={c.chave} conta={c} contatos={contatos} aberta={abertas.has(c.chave)} onAlternar={() => alternar(c.chave)} />
        ))}
      </div>
    </div>
  );
}
