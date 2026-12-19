"use client";
// Tecnologias em Produto = ecossistema digital do cliente, para repassar a Tech
// depois (regra 8). Não é a stack do CITi.
import type { ProdutoVisao } from "../../lib/api";
import { APreencher, Etiqueta, caixa, rotuloSecao, type TomEtiqueta } from "./ui";

export default function Tecnologias({ visao, clienteNome }: { visao: ProdutoVisao; clienteNome: string }) {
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
                    <td style={{ padding: "10px 8px", color: "var(--ds-text)", fontWeight: 600 }}>{s.nome}</td>
                    <td style={{ padding: "10px 8px", color: "var(--ds-text-2)" }}>{s.o_que_se_sabe || <APreencher />}</td>
                    <td style={{ padding: "10px 8px" }}>{s.situacao ? <Etiqueta tom={(s.situacao_tom ?? "ni") as TomEtiqueta}>{s.situacao}</Etiqueta> : <APreencher />}</td>
                    <td style={{ padding: "10px 8px", color: "var(--ds-text-2)" }}>{s.produto_stack || <APreencher />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
        <section style={caixa} aria-label="Acessos">
          <p style={rotuloSecao}>Acessos</p>
          <p style={{ margin: 0, fontSize: 13, color: "var(--ds-text-2)", whiteSpace: "pre-line" }}>{p.tec_acessos || <APreencher />}</p>
        </section>
        <section style={caixa} aria-label="Lacunas de acesso">
          <p style={rotuloSecao}>Lacunas de acesso</p>
          <p style={{ margin: 0, fontSize: 13, color: "var(--ds-text-2)", whiteSpace: "pre-line" }}>{p.tec_lacunas || <APreencher />}</p>
        </section>
      </div>
    </div>
  );
}
