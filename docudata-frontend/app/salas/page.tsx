"use client";
// Salas: pedidos que esperam a minha resposta, os meus e, para quem vê, os dos outros.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import CancelarSalaModal from "../components/salas/CancelarSalaModal";
import PedirSalaModal from "../components/salas/PedirSalaModal";
import ReservarSalaModal from "../components/salas/ReservarSalaModal";
import ResponderSalaModal from "../components/salas/ResponderSalaModal";
import { Button, Card, Chip, EmptyState, ErrorNotice, PageHeader, Select } from "../components/ds";
import { getSalas, type PainelSalas, type PedidoSala } from "../lib/api";
import { ehDiretoria, veLideranca } from "../lib/cargos";
import { ds, labelStyle, type Tone } from "../lib/ds";
import { agoraEmBrasilia, aguardando, ETAPAS, horarioPassou, horarioPorExtenso, MUDANCA_DE_HORARIO, quando, separarPedidos } from "../lib/salas";
import { useAtualizacaoAutomatica } from "../lib/useAtualizacaoAutomatica";

const toque = { minHeight: 44 } as const;
const TOM: Record<PedidoSala["status"], Tone> = { aguardando_gerente: "amber", aguardando_diretoria: "violet", recusado: "red", aprovado: "green", cancelado: "neutral" };

function CartaoPedido({ pedido: p, agora, onResponder, onCancelar }: { pedido: PedidoSala; agora: string; onResponder?: () => void; onCancelar: () => void }) {
  const linha = { margin: 0, fontSize: 13.5, color: ds.text2, overflowWrap: "anywhere" } as const;
  return (
    <Card>
      <article aria-label={p.titulo} style={{ padding: 18, display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {p.urgente && <Chip tone="red">Urgente</Chip>}
          <Chip tone={TOM[p.status]} dot>{aguardando(p) ? "Aguardando" : p.reserva_direta && p.status === "aprovado" ? "Reservado" : ETAPAS[p.status]}</Chip>
          {horarioPassou(p, agora) && <Chip tone="amber">Horário já passou sem resposta</Chip>}
        </div>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{p.titulo}</h3>
        <p style={{ ...linha, color: ds.muted }}>
          {p.reserva_direta ? `${p.projeto_nome ? `${p.projeto_nome} · ` : ""}Reservado por ` : `${p.projeto_nome ?? "Sem projeto"} · pedido por `}
          {p.meu ? "você" : p.solicitante} em {quando((p.reserva_direta && p.diretoria?.em) || p.criado_em)}
        </p>
        {/* Reserva direta mostra só o horário reservado. */}
        <p style={{ ...linha, color: ds.text }}>{p.reserva_direta && p.sala_inicio && p.sala_fim ? horarioPorExtenso(p.sala_inicio, p.sala_fim) : horarioPorExtenso(p.inicio, p.fim)}</p>
        {!p.reserva_direta && p.alt_inicio && p.alt_fim && <p style={linha}>Alternativo: {horarioPorExtenso(p.alt_inicio, p.alt_fim)}</p>}
        {p.descricao && <p style={{ ...linha, whiteSpace: "pre-wrap" }}>{p.descricao}</p>}

        <div style={{ display: "flex", flexDirection: "column", gap: 4, borderTop: `1px solid ${ds.border}`, paddingTop: 10 }}>
          {p.status !== "recusado" && p.gerente && <p style={linha}>Encaminhado por {p.gerente.nome} em {quando(p.gerente.em)}.</p>}
          {aguardando(p) && <p style={linha}>{ETAPAS[p.status]}.</p>}
          {p.status === "cancelado" && <p style={linha}>Cancelado por {p.meu ? "você" : p.solicitante}{p.cancelado_em ? ` em ${quando(p.cancelado_em)}` : ""}.</p>}
          {p.status === "recusado" && (() => {
            const quem = p.recusado_por === "gerente" ? p.gerente : p.diretoria;
            return (
              <>
                <p style={linha}>Recusado {quem ? `por ${quem.nome} em ${quando(quem.em)}` : p.recusado_por === "gerente" ? "pela gerência" : "pela diretoria"}.</p>
                <p style={{ ...linha, color: ds.red }}>Motivo: {p.motivo_recusa}</p>
              </>
            );
          })()}
          {p.status === "aprovado" && (
            <>
              {!p.reserva_direta && <p style={linha}>Aprovado{p.diretoria ? ` por ${p.diretoria.nome} em ${quando(p.diretoria.em)}` : ""}.</p>}
              <p style={{ ...linha, color: ds.green, fontWeight: 600 }}>Sala: {p.sala}</p>
              {!p.reserva_direta && p.sala_inicio && p.sala_fim && (
                <p style={linha}>{horarioPorExtenso(p.sala_inicio, p.sala_fim)}{p.horario ? ` (${MUDANCA_DE_HORARIO[p.horario]})` : ""}</p>
              )}
              {p.meu && p.na_agenda === false && (
                <p style={linha}>
                  Não entrou na sua agenda do Google.{" "}
                  <Link href="/perfil" style={{ display: "inline-flex", alignItems: "center", ...toque, color: ds.green, fontWeight: 600 }}>Conferir a conexão em Meu perfil</Link>
                </p>
              )}
            </>
          )}
        </div>
        {(onResponder || p.posso_cancelar) && (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {onResponder && <Button variant="primary" onClick={onResponder} style={toque}>Responder</Button>}
            {p.posso_cancelar && <Button variant="danger" onClick={onCancelar} style={toque}>{p.reserva_direta ? "Cancelar reserva" : "Cancelar pedido"}</Button>}
          </div>
        )}
      </article>
    </Card>
  );
}

function Bloco({ titulo, pedidos, vazio, agora, onResponder, onCancelar, filtro }: {
  titulo: string; pedidos: PedidoSala[]; vazio: string; agora: string; onResponder?: (p: PedidoSala) => void;
  onCancelar: (p: PedidoSala) => void; filtro?: React.ReactNode;
}) {
  return (
    <section aria-label={titulo} style={{ display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600, color: ds.white }}>{titulo} ({pedidos.length})</h2>
        {filtro}
      </div>
      {pedidos.length === 0 ? <EmptyState>{vazio}</EmptyState> : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(340px, 100%), 1fr))", gap: 12, alignItems: "start" }}>
          {pedidos.map((p) => <CartaoPedido key={p.id} pedido={p} agora={agora} onResponder={onResponder && (() => onResponder(p))} onCancelar={() => onCancelar(p)} />)}
        </div>
      )}
    </section>
  );
}

export default function SalasPage() {
  const auth = useAuth();
  const permitido = !!auth && auth.cargo !== "operacoes";
  const [dados, setDados] = useState<PainelSalas | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [situacao, setSituacao] = useState("");
  const [pedindo, setPedindo] = useState(false);
  const [reservando, setReservando] = useState(false);
  const [respondendo, setRespondendo] = useState<PedidoSala | null>(null);
  const [cancelando, setCancelando] = useState<PedidoSala | null>(null);

  const carregar = useCallback(async () => {
    try {
      setDados(await getSalas());
      setErro("");
    } catch (e) {
      setErro((e as Error).message);
    }
  }, []);

  useEffect(() => { if (permitido) void carregar(); }, [permitido, carregar]);
  useAtualizacaoAutomatica(() => { if (permitido) void carregar(); });

  if (auth && !permitido) return <ErrorNotice>Operações não pede nem vê pedidos de sala.</ErrorNotice>;

  const { responder, meus, outros } = separarPedidos(dados?.pedidos ?? []);
  const agora = agoraEmBrasilia();
  const diretoria = ehDiretoria(auth?.cargo); // responde e reserva direto, sem pedir
  const cancelar = (p: PedidoSala) => { setAviso(""); setCancelando(p); };

  return (
    <>
      <PageHeader eyebrow="Trabalho" title="Salas" subtitle={diretoria ? "Reserve uma sala e responda os pedidos de Tech e Produto, com ou sem projeto. Em cada pedido, vale a primeira resposta." : "Peça uma sala, com ou sem projeto, e acompanhe a resposta."} />

      {dados?.pode_pedir && (
        <Button variant="primary" onClick={() => { setAviso(""); setPedindo(true); }} style={{ ...toque, alignSelf: "flex-start" }}>Pedir sala</Button>
      )}
      {dados?.pode_reservar && (
        <Button variant="primary" onClick={() => { setAviso(""); setReservando(true); }} style={{ ...toque, alignSelf: "flex-start" }}>Reservar sala</Button>
      )}
      {aviso && <p role="status" style={{ margin: 0, fontSize: 14, color: ds.green }}>{aviso}</p>}
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}

      {dados && (
        <>
          {(responder.length > 0 || diretoria) && <Bloco titulo="Para responder" pedidos={responder} vazio="Nenhum pedido espera a sua resposta." agora={agora} onCancelar={cancelar} onResponder={(p) => { setAviso(""); setRespondendo(p); }} />}
          {(meus.length > 0 || !diretoria) && <Bloco titulo={diretoria ? "Minhas reservas" : "Meus pedidos"} pedidos={meus} agora={agora} onCancelar={cancelar}
            vazio={dados.pode_pedir ? "Você ainda não pediu nenhuma sala. Use o botão Pedir sala." : "Você não tem pedidos de sala."} />}
          {(outros.length > 0 || veLideranca(auth?.cargo)) && (
            <Bloco titulo="Outros pedidos" agora={agora} onCancelar={cancelar}
              pedidos={outros.filter((p) => !situacao || p.status === situacao)}
              vazio={situacao ? "Nenhum pedido nessa situação." : "Nenhum pedido de outras pessoas por aqui."}
              filtro={
                <label style={{ ...labelStyle, display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  Situação
                  <Select value={situacao} onChange={(e) => setSituacao(e.target.value)} style={{ ...toque, width: "auto", maxWidth: "100%" }}>
                    <option value="">Todas</option>
                    {Object.entries(ETAPAS).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                  </Select>
                </label>
              } />
          )}
        </>
      )}

      {pedindo && <PedirSalaModal onClose={() => setPedindo(false)} onEnviado={() => { setPedindo(false); setAviso("Pedido enviado."); void carregar(); }} />}
      {reservando && dados && (
        <ReservarSalaModal dados={dados} onClose={() => setReservando(false)} onReservado={() => { setReservando(false); setAviso("Sala reservada."); void carregar(); }} />
      )}
      {cancelando && (
        <CancelarSalaModal pedido={cancelando} onClose={() => setCancelando(null)} onDesatualizado={() => void carregar()}
          onCancelado={() => { setCancelando(null); const feito = cancelando.reserva_direta ? "Reserva cancelada." : "Pedido cancelado."; setAviso(cancelando.na_agenda ? `${feito} Se a reserva continuar na sua agenda do Google, apague por lá.` : feito); void carregar(); }} />
      )}
      {respondendo && dados && (
        <ResponderSalaModal pedido={respondendo} salasUsadas={dados.salas_usadas} onClose={() => setRespondendo(null)}
          onDesatualizado={() => void carregar()}
          onRespondido={(texto) => { setRespondendo(null); setAviso(texto); void carregar(); }} />
      )}
    </>
  );
}
