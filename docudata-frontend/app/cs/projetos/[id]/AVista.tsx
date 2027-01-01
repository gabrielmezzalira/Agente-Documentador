"use client";

import type { CSSProperties, ReactNode } from "react";
import { buttonClass, buttonStyle, Chip } from "../../../components/ds";
import type { CsReuniao, Project } from "../../../lib/api";
import { cardStyle, ds } from "../../../lib/ds";
import { PerguntasDoAgente } from "./PainelAgente";
import type { Agente } from "./useAgente";
import { dataBr, faltam, momentoBr, type Pendencia } from "./visaoCs";

const muted: CSSProperties = { fontSize: 13, color: ds.muted };

function Grupo({ titulo, total, children }: { titulo: string; total?: number; children: ReactNode }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <h3 style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14, fontWeight: 600, color: ds.white }}>
        {titulo}{total ? <span style={{ fontWeight: 400, color: ds.muted }}>{total}</span> : null}
      </h3>
      {children}
    </div>
  );
}

function Linhas({ itens, comData }: { itens: Pendencia[]; comData?: boolean }) {
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {itens.map((x, i) => (
        <li key={i} style={{ display: "flex", justifyContent: "space-between", gap: 14, padding: "10px 0", borderTop: `1px solid ${ds.border}` }}>
          <div style={{ minWidth: 0 }}>
            <div style={{ color: ds.text }}>{x.titulo}</div>
            {x.detalhe && <div style={muted}>{x.detalhe}</div>}
          </div>
          {comData && <span style={{ ...muted, flex: "none" }}>{x.quando}</span>}
        </li>
      ))}
    </ul>
  );
}

/** Estes já aparecem no cartão da reunião: a data não precisa virar também um tópico da conversa. */
const SO_A_DATA = /^(Reunião com o cliente|Review) marcada para |^Próximo compromisso do projeto em /;

/** O cartão responde às três dúvidas de quem tem 5 minutos: quando é, o que perguntar e, se não há reunião, por quê. */
function ProximaReuniao({ reuniao, agente, hoje, projeto }: { reuniao: CsReuniao | null; agente: Agente; hoje: Date; projeto: Project }) {
  const r = reuniao?.reuniao;
  const perguntar = (agente.dados?.situacao.retrato?.pontos_de_atencao ?? []).filter((t) => !SO_A_DATA.test(t)).slice(0, 3);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, padding: 16, borderRadius: 12, background: ds.surface2, border: `1px solid ${r ? ds.greenLine : ds.border}` }}>
      {r ? (
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "8px 16px" }}>
          <div style={{ minWidth: 0 }}>
            <div style={muted}>{r.tipo === "review" ? "Próxima review" : "Próxima reunião com o cliente"}</div>
            <div style={{ fontSize: 17, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{r.titulo}</div>
            <div style={{ fontSize: 14, color: ds.text2 }}>{r.dia_inteiro ? dataBr(r.inicio) : momentoBr(r.inicio)}{r.online ? " · online" : ""}</div>
          </div>
          <div><Chip tone="green">{faltam(r.inicio, hoje)}</Chip></div>
        </div>
      ) : (
        <div>
          <div style={{ fontWeight: 600, color: ds.white }}>Nenhuma reunião com o cliente marcada</div>
          <div style={muted}>
            {reuniao?.cobertura === "sem_codigo"
              ? `Este projeto ainda não tem código de agenda, então uma reunião pode existir e não aparecer aqui.${projeto.gerente_nome ? ` Peça a ${projeto.gerente_nome} para criar na aba Agenda.` : " O gerente cria na aba Agenda do projeto."}`
              : reuniao ? "Nada na agenda do projeto nos próximos 30 dias." : "Não foi possível consultar a agenda do projeto."}
          </div>
        </div>
      )}
      {perguntar.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 4, paddingTop: 12, borderTop: `1px solid ${ds.border}` }}>
          <span style={{ fontSize: 13, fontWeight: 600, color: ds.white }}>Para perguntar</span>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14, color: ds.text, display: "flex", flexDirection: "column", gap: 4 }}>
            {perguntar.map((t, i) => <li key={i}>{t}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}

const TOM_CONTATO = { em_dia: "green", atencao: "amber", atrasado: "red", sem_registro: "neutral" } as const;

/** Há quanto tempo o CS não fala com o cliente. Com 15 dias ou mais, ou sem registro, avisa; perto do fim, sugere juntar com o encerramento. */
function UltimoContato({ agente, projeto }: { agente: Agente; projeto: Project }) {
  const c = agente.ultimos?.contato;
  if (!c) return null;
  const fim = agente.ultimos?.encerramento;
  const avisar = c.situacao !== "em_dia";
  const aviso = !avisar ? null
    : fim ? `${fim.faltam > 0 ? `O projeto termina em ${fim.faltam} ${fim.faltam === 1 ? "dia" : "dias"}` : fim.faltam === 0 ? "O projeto termina hoje" : "O prazo do projeto já terminou"}. Dá para fazer o contato na reunião de encerramento e já enviar o CSAT/NPS.`
    : "Hora de fazer contato com o cliente.";
  const marcar = `https://calendar.google.com/calendar/render?action=TEMPLATE&text=${encodeURIComponent(`${fim ? "Reunião de encerramento" : "Contato do CS"} · ${projeto.name.trim()}`)}`;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12, padding: 16, borderRadius: 12, background: ds.surface2, border: `1px solid ${ds.border}` }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          <span style={{ fontWeight: 600, color: ds.white }}>Último contato do CS com o cliente</span>
          <Chip tone={fim && avisar ? "amber" : TOM_CONTATO[c.situacao]} dot>{c.dias === null ? "Sem registro" : c.dias === 0 ? "Hoje" : `Há ${c.dias} ${c.dias === 1 ? "dia" : "dias"}`}</Chip>
        </div>
        <span style={muted}>{c.data ? `${dataBr(c.data)}, ${c.origem}` : "Anexe a transcrição da call de feedback ou o repasse dela em Documentos."}</span>
        {aviso && <span style={{ fontSize: 14, color: ds.text }}>{aviso}</span>}
      </div>
      {avisar && <a href={marcar} target="_blank" rel="noopener noreferrer" className={buttonClass()} style={buttonStyle("secondary")}>{fim ? "Marcar encerramento" : "Marcar contato"}</a>}
    </div>
  );
}

/** "À vista": a próxima conversa, o que só o CS responde, o que está travando e as datas que vêm aí. */
export default function AVista({ agente, reuniao, projeto, pendencias, hoje }: {
  agente: Agente; reuniao: CsReuniao | null; projeto: Project; pendencias: Pendencia[]; hoje: Date;
}) {
  const agora = pendencias.filter((x) => x.quando === "agora");
  const datas = pendencias.filter((x) => x.quando !== "agora");
  const perguntas = agente.dados?.perguntas.length ?? 0;
  return (
    <section aria-label="À vista" style={{ ...cardStyle, padding: 24, display: "flex", flexDirection: "column", gap: 24, minWidth: 0 }}>
      <h2 style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>À vista</h2>
      <ProximaReuniao reuniao={reuniao} agente={agente} hoje={hoje} projeto={projeto} />
      <UltimoContato agente={agente} projeto={projeto} />
      {perguntas > 0 && <Grupo titulo="O agente precisa da sua resposta" total={perguntas}><PerguntasDoAgente agente={agente} /></Grupo>}
      <Grupo titulo="Pedindo ação agora" total={agora.length}>
        {agora.length ? <Linhas itens={agora} /> : <span style={muted}>Nada pedindo ação agora.</span>}
      </Grupo>
      {datas.length > 0 && <Grupo titulo="Datas que vêm aí"><Linhas itens={datas} comData /></Grupo>}
    </section>
  );
}
