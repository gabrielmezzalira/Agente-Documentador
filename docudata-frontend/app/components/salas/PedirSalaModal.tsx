"use client";
// Pedido de sala. Com `projetoFixo` (agenda do projeto) não há projeto para escolher.
// Busca os dados ao abrir: "hoje", os projetos e a gerência vêm do servidor.
import { useEffect, useId, useState } from "react";
import { useAuth } from "../AuthGuard";
import { getSalas, pedirSala, type PainelSalas } from "../../lib/api";
import { ds } from "../../lib/ds";
import { liderancaDireta, passaDoMaximo, precisaUrgente } from "../../lib/salas";
import { Button, ErrorNotice, Field, Input, Modal, Select, Textarea } from "../ds";

const toque = { minHeight: 44 } as const;
const caixaAviso = { fontSize: 13.5, color: ds.text, background: ds.amberSoft, border: `1px solid ${ds.amberLine}`, borderRadius: 12, padding: "12px 16px" } as const;
export type Horario = { dia: string; inicio: string; fim: string };
export const VAZIO: Horario = { dia: "", inicio: "", fim: "" };

export function CamposDeHorario({ id, sufixo, min, v, onChange }: {
  id: string; sufixo: string; min: string; v: Horario; onChange: (v: Horario) => void;
}) {
  const invertido = !!v.inicio && !!v.fim && v.fim <= v.inicio;
  return (
    <div className="ds-sala-horario">
      <Field label={`Dia${sufixo}`} htmlFor={`${id}-dia`} required>
        <Input id={`${id}-dia`} type="date" required min={min} value={v.dia} onChange={(e) => onChange({ ...v, dia: e.target.value })} style={toque} />
      </Field>
      <Field label={`Início${sufixo}`} htmlFor={`${id}-inicio`} required>
        <Input id={`${id}-inicio`} type="time" required value={v.inicio} onChange={(e) => onChange({ ...v, inicio: e.target.value })} style={toque} />
      </Field>
      <Field label={`Fim${sufixo}`} htmlFor={`${id}-fim`} required error={invertido ? "O fim precisa ser depois do início" : null}>
        <Input id={`${id}-fim`} type="time" required value={v.fim} onChange={(e) => onChange({ ...v, fim: e.target.value })} style={toque} />
      </Field>
    </div>
  );
}

export const completo = (h: Horario) => !!h.dia && !!h.inicio && h.fim > h.inicio;

export default function PedirSalaModal({ projetoFixo, onEnviado, onClose }: {
  projetoFixo?: string;
  onEnviado: () => void;
  onClose: () => void;
}) {
  const id = useId();
  const cargo = useAuth()?.cargo;
  const [dados, setDados] = useState<PainelSalas | null>(null);
  const [escolhido, setEscolhido] = useState("");
  const [titulo, setTitulo] = useState("");
  const [descricao, setDescricao] = useState("");
  const [sugerido, setSugerido] = useState(VAZIO);
  const [alternativo, setAlternativo] = useState<Horario | null>(null);
  const [urgente, setUrgente] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => { getSalas().then(setDados).catch((e) => setErro((e as Error).message)); }, []);

  const projetos = dados?.projetos ?? [];
  const projeto = projetos.find((p) => p.id === (projetoFixo ?? escolhido)); // sem escolha: pedido sem projeto
  const bloqueado = !!dados && (projetoFixo ? !projeto : !dados.pode_pedir);

  const inicio = sugerido.dia && sugerido.inicio ? `${sugerido.dia}T${sugerido.inicio}` : "";
  const altInicio = alternativo?.dia && alternativo.inicio ? `${alternativo.dia}T${alternativo.inicio}` : "";
  const primeiro = inicio || altInicio;
  const curto = !!dados && !!primeiro && precisaUrgente(dados.hoje, dados.antecedencia_dias, primeiro, altInicio);
  const longo = !!dados && [sugerido, alternativo].some((h) => !!h && completo(h)
    && passaDoMaximo(`${h.dia}T${h.inicio}`, `${h.dia}T${h.fim}`, dados.max_horas));
  const pronto = !!dados && !bloqueado && !!titulo.trim() && !!descricao.trim() && completo(sugerido)
    && (!alternativo || completo(alternativo)) && (!curto || urgente);

  async function enviar() {
    if (!pronto || enviando) return;
    setEnviando(true);
    setErro("");
    try {
      await pedirSala({
        project_id: projeto?.id ?? null, titulo: titulo.trim(), descricao: descricao.trim(),
        inicio, fim: `${sugerido.dia}T${sugerido.fim}`,
        ...(alternativo && { alt_inicio: altInicio, alt_fim: `${alternativo.dia}T${alternativo.fim}` }),
        urgente: curto && urgente,
      });
      onEnviado();
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(false);
    }
  }

  return (
    <Modal title="Pedir sala" width={560} onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} style={toque}>Cancelar</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} disabled={!pronto || enviando} style={toque}>{enviando ? "Enviando…" : "Enviar pedido"}</Button>
        </>
      }>
      {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {!dados && erro && <ErrorNotice>{erro}</ErrorNotice>}
      {bloqueado && <p style={{ margin: 0, fontSize: 14, color: ds.text2 }}>{projetoFixo ? "Não é possível pedir sala para este projeto. Projeto entregue não recebe pedidos." : "O seu cargo não pede sala."}</p>}
      {dados && !bloqueado && (
        <form id={`${id}-form`} onSubmit={(e) => { e.preventDefault(); void enviar(); }} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!projetoFixo && (
            <Field label="Projeto (opcional)" htmlFor={`${id}-projeto`}
              hint={projeto && !projeto.vai_direto
                ? `O pedido passa primeiro pela gerência do projeto${projeto.gerentes.length ? ` (${projeto.gerentes.join(" ou ")})` : ""}.`
                : "O pedido vai direto para a diretoria (CTO ou COO)."}>
              <Select id={`${id}-projeto`} value={projeto?.id ?? ""} onChange={(e) => setEscolhido(e.target.value)} style={toque}>
                <option value="">Sem projeto</option>
                {projetos.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
              </Select>
            </Field>
          )}
          <Field label="Título" htmlFor={`${id}-titulo`} required>
            <Input id={`${id}-titulo`} required maxLength={200} value={titulo} onChange={(e) => setTitulo(e.target.value)} style={toque} />
          </Field>
          <Field label="Descrição" htmlFor={`${id}-desc`} hint="O motivo do pedido." required>
            <Textarea id={`${id}-desc`} required rows={3} maxLength={4000} value={descricao} onChange={(e) => setDescricao(e.target.value)} />
          </Field>
          <CamposDeHorario id={`${id}-s`} sufixo="" min={dados.hoje} v={sugerido} onChange={setSugerido} />
          <Button variant="ghost" aria-expanded={!!alternativo} style={{ ...toque, alignSelf: "flex-start" }}
            onClick={() => setAlternativo((a) => (a ? null : { ...VAZIO, dia: sugerido.dia }))}>
            {alternativo ? "Tirar o horário alternativo" : "+ Horário alternativo"}
          </Button>
          {alternativo && <CamposDeHorario id={`${id}-a`} sufixo=" alternativo" min={dados.hoje} v={alternativo} onChange={setAlternativo} />}
          {longo && <div role="status" style={caixaAviso}>A reserva passa de {dados.max_horas} horas. Você ainda pode enviar.</div>}
          {curto && (
            <div style={{ ...caixaAviso, display: "flex", flexDirection: "column", gap: 8 }}>
              <span role="status">
                Salas são pedidas com {dados.antecedencia_dias} dias de antecedência. Se for urgente, marque abaixo e envie. Se não for, fale
                pessoalmente com a sua liderança direta: {liderancaDireta(cargo, !!projeto?.vai_direto, projeto?.gerentes ?? null)}.
              </span>
              <label style={{ ...toque, display: "flex", alignItems: "center", gap: 10, fontWeight: 600, cursor: "pointer" }}>
                <input type="checkbox" checked={urgente} onChange={(e) => setUrgente(e.target.checked)} style={{ width: 20, height: 20, flexShrink: 0, accentColor: ds.green }} />
                É urgente
              </label>
            </div>
          )}
          {erro && <ErrorNotice>{erro}</ErrorNotice>}
        </form>
      )}
    </Modal>
  );
}
