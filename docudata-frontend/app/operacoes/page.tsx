"use client";
// Operações (COO e Owner): quem está em Operações e quais projetos cada pessoa acompanha, só para leitura.
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import BuscaPessoa from "../components/BuscaPessoa";
import { PessoaComFoto } from "../components/Avatar";
import { Button, Card, EmptyState, ErrorNotice, Modal, PageHeader } from "../components/ds";
import {
  adicionarPessoaOperacoes, getOperacoes, listCandidatosOperacoes, removerPessoaOperacoes, salvarProjetosOperacoes,
  type CandidatoOperacoes, type PessoaOperacoes, type ProjetoOperacoes,
} from "../lib/api";
import { ds, labelStyle } from "../lib/ds";

const GRUPOS = [{ subarea: "dados", titulo: "Tech" }, { subarea: "dev", titulo: "Produto" }] as const;
const toque = { minHeight: 44 } as const;

function CartaoPessoa({ pessoa, projetos, onSalvo, onTirar }: {
  pessoa: PessoaOperacoes;
  projetos: ProjetoOperacoes[];
  onSalvo: (p: PessoaOperacoes) => void;
  onTirar: () => void;
}) {
  const salvos = pessoa.projetos.map((p) => p.id);
  const [marcados, setMarcados] = useState(() => new Set(salvos));
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const mudou = marcados.size !== salvos.length || salvos.some((id) => !marcados.has(id));
  // Projeto entregue já liberado não vem na lista de escolha: entra aqui para salvar sem perdê-lo.
  const opcoes = [...projetos, ...pessoa.projetos.filter((p) => !projetos.some((o) => o.id === p.id))];

  function alternar(id: string) {
    setAviso("");
    setMarcados((atual) => {
      const novo = new Set(atual);
      if (!novo.delete(id)) novo.add(id);
      return novo;
    });
  }

  async function salvar() {
    setSalvando(true);
    setErro("");
    try {
      onSalvo(await salvarProjetosOperacoes(pessoa.id, [...marcados]));
      setAviso("Projetos salvos.");
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Card>
      <section aria-label={pessoa.nome} style={{ padding: 18, display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <PessoaComFoto nome={pessoa.nome}><span style={{ fontSize: 15, fontWeight: 600, color: ds.white }}>{pessoa.nome}</span></PessoaComFoto>
            <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted, overflowWrap: "anywhere" }}>{pessoa.email}</span>
          </div>
          <Button variant="danger" onClick={onTirar} style={{ ...toque, background: ds.redSoft }}>Tirar de Operações</Button>
        </div>

        {opcoes.length === 0 && <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>Não há projetos em andamento para liberar.</p>}
        {GRUPOS.map((g) => {
          const doGrupo = opcoes.filter((p) => p.subarea === g.subarea);
          if (doGrupo.length === 0) return null;
          return (
            <fieldset key={g.subarea} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
              <legend style={{ ...labelStyle, padding: 0, marginBottom: 6 }}>{g.titulo}</legend>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(220px, 100%), 1fr))", gap: "0 16px" }}>
                {doGrupo.map((p) => (
                  <label key={p.id} style={{ ...toque, display: "flex", alignItems: "center", gap: 10, fontSize: 14, color: ds.text, cursor: "pointer" }}>
                    <input type="checkbox" checked={marcados.has(p.id)} disabled={salvando} onChange={() => alternar(p.id)}
                      style={{ width: 18, height: 18, flexShrink: 0, accentColor: ds.green }} />
                    <span style={{ overflowWrap: "anywhere" }}>{p.nome}{p.entregue ? " (entregue)" : ""}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          );
        })}

        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <Button variant="primary" onClick={salvar} disabled={!mudou || salvando} style={toque}>{salvando ? "Salvando…" : "Salvar projetos"}</Button>
          <span role="status" style={{ fontSize: 13, color: mudou ? ds.amber : ds.muted }}>
            {mudou ? "Há mudanças não salvas." : aviso || `${salvos.length} ${salvos.length === 1 ? "projeto liberado" : "projetos liberados"}.`}
          </span>
        </div>
      </section>
    </Card>
  );
}

export default function OperacoesPage() {
  const auth = useAuth();
  const permitido = auth?.cargo === "coo" || auth?.cargo === "owner";
  const [pessoas, setPessoas] = useState<PessoaOperacoes[] | null>(null);
  const [projetos, setProjetos] = useState<ProjetoOperacoes[]>([]);
  const [candidatos, setCandidatos] = useState<CandidatoOperacoes[]>([]);
  const [erro, setErro] = useState("");
  const [adicionando, setAdicionando] = useState(false);
  const [tirando, setTirando] = useState<PessoaOperacoes | null>(null);
  const [removendo, setRemovendo] = useState(false);
  const [erroRemover, setErroRemover] = useState("");

  const carregar = useCallback(async () => {
    try {
      const [painel, lista] = await Promise.all([getOperacoes(), listCandidatosOperacoes()]);
      setPessoas(painel.pessoas);
      setProjetos(painel.projetos);
      setCandidatos(lista);
    } catch (e) {
      setErro((e as Error).message);
    }
  }, []);

  useEffect(() => { if (permitido) void carregar(); }, [permitido, carregar]);

  async function adicionar(id: string) {
    const c = candidatos.find((x) => x.id === id);
    if (!c) return;
    setErro("");
    if (c.projetos_ativos.length > 0) {
      setErro(`${c.nome} está no squad de ${c.projetos_ativos.join(", ")}. Tire a pessoa do squad antes de colocar em Operações.`);
      return;
    }
    setAdicionando(true);
    try {
      await adicionarPessoaOperacoes(id);
      await carregar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setAdicionando(false);
    }
  }

  async function tirar() {
    if (!tirando) return;
    setRemovendo(true);
    setErroRemover("");
    try {
      await removerPessoaOperacoes(tirando.id);
      setTirando(null);
      await carregar();
    } catch (e) {
      setErroRemover((e as Error).message);
    } finally {
      setRemovendo(false);
    }
  }

  if (auth && !permitido) return <ErrorNotice>Só COO e Owner abrem esta tela.</ErrorNotice>;

  return (
    <>
      <PageHeader
        eyebrow="Acesso"
        title="Operações"
        subtitle="Quem está em Operações vê a situação, as métricas, as tasks e as notas dos operacionais nos projetos que você liberar, sem alterar nada."
      />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!pessoas && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}

      {pessoas && (
        <>
          <div className="ds-op-busca" style={{ display: "flex", flexDirection: "column", gap: 6, maxWidth: 520 }}>
            <span style={labelStyle}>Colocar alguém em Operações</span>
            <BuscaPessoa
              rotulo="Buscar pessoa pelo nome"
              placeholder="Digite o nome da pessoa"
              desabilitado={adicionando}
              vazio="Ninguém com esse nome entre os operacionais."
              opcoes={candidatos.map((c) => ({
                chave: c.id,
                nome: c.nome,
                detalhe: c.projetos_ativos.length ? `Está no squad de ${c.projetos_ativos.join(", ")}: tire do squad antes` : c.email,
              }))}
              onEscolher={(o) => void adicionar(o.chave)}
            />
            {adicionando && <span role="status" style={{ fontSize: 13, color: ds.muted }}>Adicionando…</span>}
          </div>

          {pessoas.length === 0 && <EmptyState>Ninguém em Operações ainda. Busque uma pessoa pelo nome para começar.</EmptyState>}
          {pessoas.map((p) => (
            <CartaoPessoa key={p.id} pessoa={p} projetos={projetos}
              onSalvo={(nova) => setPessoas((atual) => (atual ?? []).map((x) => (x.id === nova.id ? nova : x)))}
              onTirar={() => { setErroRemover(""); setTirando(p); }} />
          ))}
        </>
      )}

      {tirando && (
        <Modal title="Tirar de Operações" width={440} onClose={() => setTirando(null)}
          footer={
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, flexWrap: "wrap" }}>
              <Button variant="ghost" onClick={() => setTirando(null)} disabled={removendo} style={toque}>Cancelar</Button>
              <Button variant="danger" onClick={tirar} disabled={removendo} style={toque}>{removendo ? "Tirando…" : "Tirar de Operações"}</Button>
            </div>
          }>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6, color: ds.text2 }}>
              Quer mesmo tirar {tirando.nome} de Operações? A pessoa volta a ser operacional e deixa de ver os projetos liberados.
            </p>
            {erroRemover && <ErrorNotice>{erroRemover}</ErrorNotice>}
          </div>
        </Modal>
      )}
    </>
  );
}
