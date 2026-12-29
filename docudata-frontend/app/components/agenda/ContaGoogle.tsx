"use client";
// Conta do Google da pessoa. Conectar (Perfil) e mostrar a agenda à equipe são passos separados;
// o aviso do que os colegas verão vem sempre antes de permitir.
import { useEffect, useState, type ReactNode } from "react";
import { agendaApi, type ContaGoogle as Conta } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Card, ErrorNotice } from "../ds";

const RETORNOS: Record<string, string> = {
  cancelado: "Você cancelou a conexão com o Google.",
  sem_permissao: "Para conectar, deixe marcada a permissão de ver e editar eventos na tela do Google.",
  outra_conta: "Essa conta não é do CITi. Conecte a que termina em @citi.org.br.",
  invalido: "O pedido de conexão expirou. Tente de novo.",
  erro: "Não foi possível conectar ao Google. Tente de novo.",
};

/** Mensagem de erro da volta do Google (`?google=`), que some do endereço. */
export function useRetornoGoogle(): string | null {
  const [retorno, setRetorno] = useState<string | null>(null);
  useEffect(() => {
    const url = new URL(window.location.href);
    const r = url.searchParams.get("google");
    if (!r) return;
    setRetorno(RETORNOS[r] ?? null);
    url.searchParams.delete("google");
    window.history.replaceState(null, "", url);
  }, []);
  return retorno;
}

function useAcao() {
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const fazer = async (acao: () => Promise<unknown>) => {
    setErro(null); setOcupado(true);
    try { await acao(); } catch (e) { setErro((e as Error).message); }
    setOcupado(false);
  };
  /** Leva ao Google, que devolve a pessoa em `voltar`. */
  const conectar = (voltar: string, liberar: boolean) => void fazer(async () => {
    const { url } = await agendaApi.conectar(voltar, liberar);
    window.location.assign(url);
  });
  return { erro, ocupado, fazer, conectar };
}

function OQueVeem() {
  return (
    <ul style={{ margin: 0, paddingLeft: 20 }}>
      <li>Quem está nos mesmos projetos que você, líderes, CTO, COO e owners veem o <b>título e o horário</b> de todos os compromissos da sua agenda principal, inclusive os pessoais.</li>
      <li>Um compromisso marcado como <b>Particular</b> no Google aparece só como “Ocupado”.</li>
      <li>Nos compromissos do projeto, a equipe também vê descrição, local, convidados e link da chamada.</li>
      <li>O DocuData não guarda seus compromissos, e você pode retirar o acesso quando quiser.</li>
    </ul>
  );
}

const linha = { display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 12.5, color: ds.muted } as const;
const bloco = { padding: 18, display: "flex", flexDirection: "column", gap: 10, fontSize: 14, color: ds.text2, lineHeight: 1.6 } as const;
const Titulo = ({ children }: { children: ReactNode }) => <b style={{ color: ds.text, fontSize: 15 }}>{children}</b>;

/** Na Agenda: conectar, permitir ou retirar o acesso. */
export default function ContaGoogle({ conta, voltar, onMudou }: {
  conta: Conta;
  /** Endereço interno para onde o Google devolve a pessoa. */
  voltar: string;
  onMudou: () => void;
}) {
  const { erro, ocupado, fazer, conectar } = useAcao();
  const [confirmar, setConfirmar] = useState(false);

  if (conta.estado === "conectado" || conta.estado === "indisponivel") {
    return (
      <div style={linha}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <span>Google Calendar conectado: {conta.email}</span>
        {confirmar ? (
          <>
            <span style={{ color: ds.text2 }}>Seus compromissos somem do DocuData. No Google, nada muda.</span>
            <Button size="sm" variant="danger" disabled={ocupado} onClick={() => void fazer(async () => { await agendaApi.retirarPermissao(); setConfirmar(false); onMudou(); })}>Retirar acesso</Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirmar(false)}>Cancelar</Button>
          </>
        ) : <Button size="sm" variant="ghost" onClick={() => setConfirmar(true)}>Parar de mostrar minha agenda</Button>}
      </div>
    );
  }
  const soPermitir = conta.estado === "sem_permissao";
  return (
    <Card>
      <div style={bloco}>
        <Titulo>
          {soPermitir ? "Permita o acesso ao seu Google Calendar"
            : conta.estado === "expirada" ? "Sua conexão com o Google expirou" : "Conecte sua conta Google do CITi"}
        </Titulo>
        <span>
          {soPermitir ? `Sua conta ${conta.email} está conectada. Ao permitir, ` : "Com a conta conectada, "}
          você marca compromissos por aqui e a equipe enxerga sua agenda. Antes, saiba o que os outros verão:
        </span>
        <OQueVeem />
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <div>
          {soPermitir
            ? <Button variant="primary" disabled={ocupado} onClick={() => void fazer(async () => { await agendaApi.permitir(); onMudou(); })}>Entendi, permitir acesso</Button>
            : <Button variant="primary" disabled={ocupado} onClick={() => conectar(voltar, true)}>{ocupado ? "Abrindo o Google…" : "Entendi, conectar conta Google"}</Button>}
        </div>
      </div>
    </Card>
  );
}

/** No Perfil: só a conexão da conta. Mostrar a agenda se decide na Agenda. */
export function ContaGooglePerfil({ configurado, conta, onMudou }: { configurado: boolean; conta: Conta; onMudou: () => void }) {
  const { erro, ocupado, fazer, conectar } = useAcao();
  const [confirmar, setConfirmar] = useState(false);
  const conectada = conta.estado !== "sem_conexao" && conta.estado !== "expirada";
  return (
    <Card>
      <div style={bloco}>
        <Titulo>Conta Google do CITi</Titulo>
        {!configurado ? <span>A conexão com o Google ainda não está ativada no servidor.</span> : (
          <>
            {conectada && <span>Conectada: <b style={{ color: ds.text }}>{conta.email}</b></span>}
            <span>
              {conta.estado === "expirada" ? "A conexão expirou. Conecte de novo para a agenda voltar a funcionar."
                : conta.estado === "sem_conexao" ? "Conecte para usar o Google Calendar na Agenda dos projetos. Ninguém vê seus compromissos até você permitir lá."
                : conta.estado === "sem_permissao" ? "Ninguém vê seus compromissos ainda. Para mostrar à equipe, abra a Agenda de um projeto e permita o acesso."
                : "Sua agenda aparece para quem está nos mesmos projetos, para líderes, CTO, COO e owners."}
            </span>
            {erro && <ErrorNotice>{erro}</ErrorNotice>}
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              {!conectada && <Button variant="primary" disabled={ocupado} onClick={() => conectar("/perfil", false)}>{ocupado ? "Abrindo o Google…" : "Conectar conta Google"}</Button>}
              {conta.estado === "conectado" && !confirmar && (
                <Button disabled={ocupado} onClick={() => void fazer(async () => { await agendaApi.retirarPermissao(); onMudou(); })}>Parar de mostrar minha agenda</Button>
              )}
              {conta.estado !== "sem_conexao" && (confirmar ? (
                <>
                  <span>A conta sai do DocuData. No Google, nada muda.</span>
                  <Button variant="danger" disabled={ocupado} onClick={() => void fazer(async () => { await agendaApi.desconectar(); setConfirmar(false); onMudou(); })}>Confirmar: desconectar</Button>
                  <Button variant="ghost" onClick={() => setConfirmar(false)}>Cancelar</Button>
                </>
              ) : <Button variant="ghost" onClick={() => setConfirmar(true)}>Desconectar</Button>)}
            </div>
          </>
        )}
      </div>
    </Card>
  );
}
