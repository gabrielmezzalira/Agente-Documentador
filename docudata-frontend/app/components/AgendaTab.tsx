"use client";
// Aba Agenda (Tech e PTA): uma semana por vez, com os eventos que a gestão cadastra.
// Em Produto a agenda é outra (produto/Agenda.tsx), montada pelas semanas do contrato.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { agendaApi, getAgenda, type AgendaSemana, type ProdutoItemAgenda } from "../lib/api";
import { ErrorNotice } from "./ds";
import { Adicionar, EdicaoContexto, botao, botaoLink, type Edicao } from "./produto/edicao";
import { FormEvento, GradeSemana, LegendaAgenda } from "./produto/SemanaAgenda";
import { caixa } from "./produto/ui";

/** "2026-12-28" + 7 → "2027-01-04", sem depender do fuso de quem abre. */
function somarDias(iso: string, dias: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + dias);
  return d.toISOString().slice(0, 10);
}

export default function AgendaTab({ projectId, podeGerir }: { projectId: string; podeGerir: boolean }) {
  const [semana, setSemana] = useState<AgendaSemana | null>(null);
  const [editando, setEditando] = useState<{ item: ProdutoItemAgenda; data: string } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const pedido = useRef(0);

  /** Abre a semana que contém o dia; sem dia, a atual. */
  const abrir = useCallback(async (dia?: string) => {
    const n = ++pedido.current;
    try {
      const s = await getAgenda(projectId, dia);
      if (n === pedido.current) setSemana(s);  // clique rápido: vale a última semana pedida
    } catch (e) {
      if (n === pedido.current) setErro((e as Error).message);
    }
  }, [projectId]);

  useEffect(() => { setErro(null); void abrir(); }, [abrir]);

  const pode = podeGerir && !!semana?.ativo;
  const edicao = useMemo<Edicao>(() => ({
    pode, ativo: pode, projectId,
    executar: async (fn) => {
      setErro(null);
      try { await fn(); return true; }
      catch (e) { setErro((e as Error).message || "Não foi possível salvar"); return false; }
    },
  }), [pode, projectId]);

  if (!semana) return erro ? <ErrorNotice>{erro}</ErrorNotice> : <p style={{ color: "var(--ds-muted)", fontSize: 13 }}>Carregando…</p>;

  const ir = (dia?: string) => { setEditando(null); setErro(null); void abrir(dia); };
  /** Depois de salvar, mostra a semana do evento, mesmo que a data seja de outra. */
  const salvar = async (v: Record<string, unknown>, fn: () => Promise<unknown>) => {
    const ok = await edicao.executar(fn);
    if (ok) { setEditando(null); await abrir(String(v.data)); }
    return ok;
  };
  const naSemana = semana.hoje >= semana.segunda && semana.hoje < somarDias(semana.segunda, 7);
  const id = editando?.item.evento_id;

  return (
    <EdicaoContexto.Provider value={edicao}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        {!semana.ativo && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>A agenda ainda não está ativada no servidor.</p>}
        <section style={caixa} aria-label="Semana">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
            <h2 aria-live="polite" style={{ margin: 0, fontSize: 17, fontWeight: 650, color: "var(--ds-white)" }}>{semana.rotulo} de {somarDias(semana.segunda, 4).slice(0, 4)}</h2>
            <div style={{ display: "flex", gap: 6 }}>
              <button type="button" style={botao} onClick={() => ir(somarDias(semana.segunda, -7))}>← Anterior</button>
              <button type="button" style={botao} onClick={() => ir()}>Hoje</button>
              <button type="button" style={botao} onClick={() => ir(somarDias(semana.segunda, 7))}>Próxima →</button>
            </div>
          </div>

          {pode && editando && id ? (
            <div key={id} style={{ marginBottom: 12, padding: 10, borderRadius: 10, border: "1px solid var(--ds-border)" }}>
              <FormEvento
                inicial={{ data: editando.data, hora: editando.item.hora ?? "", tipo: editando.item.tipo, titulo: editando.item.titulo, detalhe: editando.item.detalhe ?? "" }}
                onSalvar={async (v) => { await salvar(v, () => agendaApi.editar(id, v)); }}
                onCancelar={() => setEditando(null)} />
              <button type="button" style={{ ...botaoLink, color: "var(--ds-red)", marginTop: 6 }}
                onClick={() => void salvar({ data: editando.data }, () => agendaApi.apagar(id))}>
                Apagar evento
              </button>
            </div>
          ) : (
            <div style={{ marginBottom: 10 }}>
              <Adicionar rotulo="Evento">
                {(fechar) => (
                  <FormEvento inicial={{ data: naSemana ? semana.hoje : semana.segunda, hora: "", tipo: "cliente", titulo: "", detalhe: "" }}
                    onSalvar={async (v) => { if (await salvar(v, () => agendaApi.criar(projectId, v))) fechar(); }}
                    onCancelar={fechar} />
                )}
              </Adicionar>
            </div>
          )}

          <GradeSemana dias={semana.dias} hoje={semana.hoje}
            onEditar={pode ? (item) => {
              const dia = semana.dias.find((d) => d.itens.includes(item));
              if (dia) setEditando({ item, data: dia.data });
            } : undefined} />
          <LegendaAgenda comTasks={false} />
        </section>
      </div>
    </EdicaoContexto.Provider>
  );
}
