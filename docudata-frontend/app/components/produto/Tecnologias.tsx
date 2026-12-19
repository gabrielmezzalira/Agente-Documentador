"use client";
// Tecnologias em Produto = ecossistema digital do cliente, para repassar a Tech
// depois (regra 8). Não é a stack do CITi.
import { useState } from "react";
import { produtoApi, type ProdutoVisao } from "../../lib/api";
import { Adicionar, CampoEditavel, botao, botaoLink, botaoPrimario, entrada, useEdicao } from "./edicao";
import { APreencher, Etiqueta, caixa, rotuloSecao, type TomEtiqueta } from "./ui";

const SITUACOES: [string, "and" | "ok" | "cli" | "ni"][] = [["Em mapeamento", "and"], ["Mapeado", "ok"], ["Aguardando cliente", "cli"], ["Planejado", "ni"], ["A mapear", "ni"]];

export default function Tecnologias({ visao, clienteNome }: { visao: ProdutoVisao; clienteNome: string }) {
  const { pode, projectId, executar } = useEdicao();
  const p = visao.projeto;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section style={caixa} aria-label="Ecossistema digital do cliente">
        <h2 style={{ margin: 0, fontSize: 18, color: "var(--ds-white)" }}>Ecossistema digital {clienteNome ? `de ${clienteNome}` : "do cliente"}</h2>
        <p style={{ margin: "4px 0 16px", fontSize: 13, color: "var(--ds-muted)" }}>O que o cliente usa hoje, para repassar a Tech.</p>
        {!visao.sistemas.length ? (
          <p style={{ margin: 0, fontSize: 13, color: "var(--ds-text-2)" }}>Nenhum sistema do cliente cadastrado. <APreencher /></p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr style={{ textAlign: "left", color: "var(--ds-muted)", fontSize: 11.5, textTransform: "uppercase", letterSpacing: "0.06em" }}>
                  <th style={{ padding: "6px 8px" }}>Sistema</th>
                  <th style={{ padding: "6px 8px" }}>O que se sabe</th>
                  <th style={{ padding: "6px 8px" }}>Situação</th>
                  <th style={{ padding: "6px 8px" }}>Produto ou stack</th>
                </tr>
              </thead>
              <tbody>
                {visao.sistemas.map((s) => (
                  <tr key={s.id} style={{ borderTop: "1px solid var(--ds-border)", verticalAlign: "top" }}>
                    <td style={{ padding: "10px 8px", color: "var(--ds-text)", fontWeight: 600 }}>
                      <CampoEditavel rotulo="nome do sistema" valor={s.nome} onSalvar={(v) => produtoApi.editar("sistemas", s.id, { nome: v ?? s.nome })} />
                      {pode && <div><button type="button" style={{ ...botaoLink, color: "var(--ds-muted)" }} onClick={() => void executar(() => produtoApi.apagar("sistemas", s.id))}>apagar</button></div>}
                    </td>
                    <td style={{ padding: "10px 8px", color: "var(--ds-text-2)" }}>
                      <CampoEditavel rotulo={`o que se sabe de ${s.nome}`} tipo="textarea" valor={s.o_que_se_sabe} onSalvar={(v) => produtoApi.editar("sistemas", s.id, { o_que_se_sabe: v })} />
                    </td>
                    <td style={{ padding: "10px 8px" }}>
                      {pode ? (
                        <select aria-label={`Situação de ${s.nome}`} value={s.situacao ?? ""} style={entrada}
                          onChange={(e) => { const it = SITUACOES.find(([n]) => n === e.target.value); void executar(() => produtoApi.editar("sistemas", s.id, { situacao: it?.[0] ?? null, situacao_tom: it?.[1] ?? null })); }}>
                          <option value="">[a preencher]</option>
                          {s.situacao && !SITUACOES.some(([n]) => n === s.situacao) && <option value={s.situacao}>{s.situacao}</option>}
                          {SITUACOES.map(([n]) => <option key={n} value={n}>{n}</option>)}
                        </select>
                      ) : s.situacao ? <Etiqueta tom={(s.situacao_tom ?? "ni") as TomEtiqueta}>{s.situacao}</Etiqueta> : <APreencher />}
                    </td>
                    <td style={{ padding: "10px 8px", color: "var(--ds-text-2)" }}>
                      <CampoEditavel rotulo={`produto ou stack de ${s.nome}`} valor={s.produto_stack} onSalvar={(v) => produtoApi.editar("sistemas", s.id, { produto_stack: v })} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <NovoSistema projectId={projectId} />
      </section>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
        <section style={caixa} aria-label="Acessos">
          <p style={rotuloSecao}>Acessos</p>
          <div style={{ fontSize: 13, color: "var(--ds-text-2)", whiteSpace: "pre-line" }}>
            <CampoEditavel rotulo="acessos" tipo="textarea" valor={p.tec_acessos} onSalvar={(v) => produtoApi.projeto(projectId, { tec_acessos: v })} />
          </div>
        </section>
        <section style={caixa} aria-label="Lacunas de acesso">
          <p style={rotuloSecao}>Lacunas de acesso</p>
          <div style={{ fontSize: 13, color: "var(--ds-text-2)", whiteSpace: "pre-line" }}>
            <CampoEditavel rotulo="lacunas de acesso" tipo="textarea" valor={p.tec_lacunas} onSalvar={(v) => produtoApi.projeto(projectId, { tec_lacunas: v })} />
          </div>
        </section>
      </div>
    </div>
  );
}

function NovoSistema({ projectId }: { projectId: string }) {
  const { executar } = useEdicao();
  const [nome, setNome] = useState("");
  const [sabe, setSabe] = useState("");
  return (
    <div style={{ marginTop: 10 }}>
      <Adicionar rotulo="Sistema do cliente">
        {(fechar) => (
          <>
            <input aria-label="Nome do sistema" placeholder="Sistema" value={nome} onChange={(e) => setNome(e.target.value)} style={{ ...entrada, width: 200 }} />
            <input aria-label="O que se sabe" placeholder="O que se sabe (opcional)" value={sabe} onChange={(e) => setSabe(e.target.value)} style={{ ...entrada, width: 300 }} />
            <button type="button" style={botaoPrimario} disabled={!nome.trim()} onClick={async () => {
              if (await executar(() => produtoApi.criar("sistemas", projectId, { nome: nome.trim(), o_que_se_sabe: sabe.trim() || null }))) { setNome(""); setSabe(""); fechar(); }
            }}>Salvar</button>
            <button type="button" style={botao} onClick={fechar}>Cancelar</button>
          </>
        )}
      </Adicionar>
    </div>
  );
}
