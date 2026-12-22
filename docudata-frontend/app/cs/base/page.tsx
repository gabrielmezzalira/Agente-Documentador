"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Button, EmptyState, ErrorNotice, Field, Input, PageHeader, Select, Textarea } from "../../components/ds";
import { listCsBase, removerCsBaseItem, salvarCsBaseItem, type CsBaseCategoria, type CsBaseItem, type CsBaseNovo } from "../../lib/api";
import { cardStyle, ds } from "../../lib/ds";

const SECOES: { categoria: CsBaseCategoria; titulo: string; vazio: string }[] = [
  { categoria: "pesquisa", titulo: "Pesquisas", vazio: "Guarde aqui o link do formulário de CSAT e NPS e a mensagem que acompanha o envio." },
  { categoria: "matriz", titulo: "Matrizes", vazio: "Nenhuma matriz guardada." },
  { categoria: "regra", titulo: "Regras e critérios", vazio: "Cadência de contato, critérios de saúde e regras de negócio de CS." },
];

const NOVO: CsBaseNovo = { categoria: "pesquisa", titulo: "", link: "", conteudo: "" };

function Formulario({ inicial, id, onSalvo, onFechar }: { inicial: CsBaseNovo; id?: string; onSalvo: (i: CsBaseItem) => void; onFechar: () => void }) {
  const [item, setItem] = useState(inicial);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const p = id ?? "novo";

  async function salvar(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro(null);
    try {
      onSalvo(await salvarCsBaseItem({ ...item, link: item.link?.trim() || null }, id));
      onFechar();
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <form onSubmit={salvar} style={{ ...cardStyle, padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
      <Field label="Seção" htmlFor={`${p}-categoria`}>
        <Select id={`${p}-categoria`} value={item.categoria} onChange={(e) => setItem({ ...item, categoria: e.target.value as CsBaseCategoria })}>
          {SECOES.map((s) => <option key={s.categoria} value={s.categoria}>{s.titulo}</option>)}
        </Select>
      </Field>
      <Field label="Título" htmlFor={`${p}-titulo`} required>
        <Input id={`${p}-titulo`} required maxLength={160} value={item.titulo} onChange={(e) => setItem({ ...item, titulo: e.target.value })} />
      </Field>
      <Field label="Link" htmlFor={`${p}-link`} hint="Formulário, planilha ou documento.">
        <Input id={`${p}-link`} type="url" value={item.link ?? ""} onChange={(e) => setItem({ ...item, link: e.target.value })} />
      </Field>
      <Field label="Texto" htmlFor={`${p}-conteudo`} hint="Mensagem de envio, perguntas ou regras.">
        <Textarea id={`${p}-conteudo`} rows={10} value={item.conteudo} onChange={(e) => setItem({ ...item, conteudo: e.target.value })} />
      </Field>
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      <div style={{ display: "flex", gap: 8 }}>
        <Button type="submit" variant="primary" disabled={salvando}>{salvando ? "Salvando…" : "Salvar"}</Button>
        <Button type="button" variant="ghost" onClick={onFechar} disabled={salvando}>Cancelar</Button>
      </div>
    </form>
  );
}

function Item({ item, onSalvo, onRemovido }: { item: CsBaseItem; onSalvo: (i: CsBaseItem) => void; onRemovido: (id: string) => void }) {
  const [editando, setEditando] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);

  if (editando) return <Formulario inicial={item} id={item.id} onSalvo={onSalvo} onFechar={() => setEditando(false)} />;

  async function copiar() {
    try {
      await navigator.clipboard.writeText([item.conteudo, item.link].filter(Boolean).join("\n\n"));
      setAviso("Copiado");
    } catch {
      setAviso("Não foi possível copiar");
    }
  }

  async function remover() {
    try {
      await removerCsBaseItem(item.id);
      onRemovido(item.id);
    } catch (e) {
      setAviso((e as Error).message);
    }
  }

  return (
    <article style={{ ...cardStyle, padding: 20, display: "flex", flexDirection: "column", gap: 10 }}>
      <h3 style={{ fontSize: 16, fontWeight: 600, color: ds.white }}>{item.titulo}</h3>
      {item.link && <a href={item.link} target="_blank" rel="noopener noreferrer" style={{ color: ds.green, fontSize: 13, overflowWrap: "anywhere" }}>{item.link}</a>}
      {item.conteudo && <p style={{ whiteSpace: "pre-wrap", color: ds.text2, fontSize: 14, maxHeight: 240, overflow: "auto", margin: 0 }}>{item.conteudo}</p>}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        {(item.link || item.conteudo) && <Button type="button" onClick={copiar}>Copiar para enviar</Button>}
        <Button type="button" variant="ghost" onClick={() => setEditando(true)}>Editar</Button>
        <Button type="button" variant="ghost" onClick={() => (confirmando ? remover() : setConfirmando(true))}>{confirmando ? "Confirmar remoção" : "Remover"}</Button>
        {aviso && <span role="status" style={{ fontSize: 13, color: ds.muted }}>{aviso}</span>}
      </div>
    </article>
  );
}

/** Base da gestão de CS: pesquisas prontas para enviar, matrizes e regras. */
export default function CsBasePage() {
  const [itens, setItens] = useState<CsBaseItem[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [criando, setCriando] = useState(false);

  useEffect(() => {
    let ativo = true;
    listCsBase()
      .then((l) => { if (ativo) setItens(l); })
      .catch((e: Error) => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, []);

  const salvo = (i: CsBaseItem) => setItens((a) => [...(a ?? []).filter((x) => x.id !== i.id), i].sort((x, y) => x.titulo.localeCompare(y.titulo, "pt-BR")));
  const removido = (id: string) => setItens((a) => (a ?? []).filter((x) => x.id !== id));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader eyebrow="CS" title="Base" subtitle="O que CS usa em qualquer conta. As respostas de cada cliente ficam anexadas no projeto dele." />
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!erro && itens === null && <EmptyState>Carregando a Base…</EmptyState>}
      {itens !== null && (
        <>
          {criando
            ? <Formulario inicial={NOVO} onSalvo={salvo} onFechar={() => setCriando(false)} />
            : <div><Button type="button" onClick={() => setCriando(true)}>Novo item</Button></div>}
          {SECOES.map((s) => {
            const meus = itens.filter((i) => i.categoria === s.categoria);
            return (
              <section key={s.categoria} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <h2 style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>{s.titulo}</h2>
                {meus.length === 0 ? <EmptyState>{s.vazio}</EmptyState> : meus.map((i) => <Item key={i.id} item={i} onSalvo={salvo} onRemovido={removido} />)}
              </section>
            );
          })}
        </>
      )}
    </div>
  );
}
