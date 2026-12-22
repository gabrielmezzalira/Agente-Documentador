"use client";
// Busca de pessoa pelo nome (ou e-mail): filtra enquanto digita, ignorando acento
// e maiúscula, e escolhe com clique, Enter ou setas. Usada para gerente e para
// operacionais, na criação do projeto e em Configurações.
import { useId, useMemo, useRef, useState, type CSSProperties } from "react";

export interface OpcaoPessoa {
  chave: string;
  nome: string;
  /** E-mail, papel ou projetos: ajuda a distinguir homônimos. */
  detalhe?: string | null;
}

export function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

export function filtrarPessoas<T extends OpcaoPessoa>(opcoes: T[], busca: string, limite = 8): T[] {
  const q = normalizar(busca);
  if (!q) return opcoes.slice(0, limite);
  const partes = q.split(/\s+/);
  return opcoes
    .filter((o) => {
      const alvo = normalizar(`${o.nome} ${o.detalhe ?? ""}`);
      return partes.every((p) => alvo.includes(p));
    })
    // quem começa com o que foi digitado vem primeiro
    .sort((a, b) => Number(!normalizar(a.nome).startsWith(q)) - Number(!normalizar(b.nome).startsWith(q)))
    .slice(0, limite);
}

const caixaEntrada: CSSProperties = {
  width: "100%", height: 40, borderRadius: 10, border: "1px solid var(--ds-inner-border)",
  background: "var(--ds-modal-bg)", color: "var(--ds-text)", fontFamily: "inherit", fontSize: 14, padding: "0 12px",
};

export default function BuscaPessoa<T extends OpcaoPessoa>({
  opcoes, onEscolher, rotulo, placeholder = "Digite o nome", onNova, vazio = "Ninguém com esse nome no DocuData.", id, desabilitado,
}: {
  opcoes: T[];
  onEscolher: (opcao: T) => void;
  rotulo: string;
  placeholder?: string;
  /** Se existir, oferece "Adicionar «nome» como pessoa nova" quando ninguém casa. */
  onNova?: (nome: string) => void;
  vazio?: string;
  id?: string;
  desabilitado?: boolean;
}) {
  const auto = useId();
  const listaId = `${id ?? auto}-lista`;
  const [busca, setBusca] = useState("");
  const [aberta, setAberta] = useState(false);
  const [ativa, setAtiva] = useState(0);
  const entrada = useRef<HTMLInputElement>(null);
  const achados = useMemo(() => filtrarPessoas(opcoes, busca), [opcoes, busca]);
  const podeNova = !!onNova && busca.trim().length > 1 && !opcoes.some((o) => normalizar(o.nome) === normalizar(busca));
  const total = achados.length + (podeNova ? 1 : 0);

  const escolher = (i: number) => {
    if (i < achados.length) onEscolher(achados[i]);
    else if (podeNova) onNova?.(busca.trim());
    else return;
    setBusca("");
    setAtiva(0);
    setAberta(false);
    entrada.current?.focus();
  };

  return (
    <div style={{ position: "relative" }}>
      <input
        ref={entrada}
        id={id}
        role="combobox"
        aria-label={rotulo}
        aria-expanded={aberta}
        aria-controls={listaId}
        aria-autocomplete="list"
        aria-activedescendant={aberta && total ? `${listaId}-${ativa}` : undefined}
        autoComplete="off"
        disabled={desabilitado}
        value={busca}
        placeholder={placeholder}
        onChange={(e) => { setBusca(e.target.value); setAberta(true); setAtiva(0); }}
        onFocus={() => setAberta(true)}
        onBlur={() => setTimeout(() => setAberta(false), 120)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setAberta(true); setAtiva((a) => Math.min(total - 1, a + 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setAtiva((a) => Math.max(0, a - 1)); }
          else if (e.key === "Enter" && aberta && total) { e.preventDefault(); escolher(ativa); }
          else if (e.key === "Escape") setAberta(false);
        }}
        style={caixaEntrada}
      />
      {aberta && (
        <ul id={listaId} role="listbox" aria-label={rotulo}
          style={{
            position: "absolute", zIndex: 30, top: 44, left: 0, right: 0, margin: 0, padding: 4, listStyle: "none",
            background: "var(--ds-modal-bg)", border: "1px solid var(--ds-inner-border)", borderRadius: 10,
            boxShadow: "0 10px 30px rgb(0 0 0 / 0.18)", maxHeight: 300, overflowY: "auto",
          }}>
          {achados.map((o, i) => (
            <li key={o.chave} id={`${listaId}-${i}`} role="option" aria-selected={i === ativa}
              onMouseDown={(e) => { e.preventDefault(); escolher(i); }}
              onMouseEnter={() => setAtiva(i)}
              style={{ padding: "8px 10px", borderRadius: 8, cursor: "pointer", background: i === ativa ? "rgb(var(--ds-fg-rgb) / 0.06)" : "transparent" }}>
              <div style={{ fontSize: 13.5, color: "var(--ds-text)", fontWeight: 600 }}>{o.nome}</div>
              {o.detalhe && <div style={{ fontSize: 12, color: "var(--ds-muted)" }}>{o.detalhe}</div>}
            </li>
          ))}
          {podeNova && (
            <li id={`${listaId}-${achados.length}`} role="option" aria-selected={ativa === achados.length}
              onMouseDown={(e) => { e.preventDefault(); escolher(achados.length); }}
              onMouseEnter={() => setAtiva(achados.length)}
              style={{ padding: "8px 10px", borderRadius: 8, cursor: "pointer", fontSize: 13, color: "var(--ds-green)", background: ativa === achados.length ? "rgb(var(--ds-fg-rgb) / 0.06)" : "transparent" }}>
              + Adicionar “{busca.trim()}” como pessoa nova
            </li>
          )}
          {!total && <li style={{ padding: "8px 10px", fontSize: 13, color: "var(--ds-muted)" }}>{vazio}</li>}
        </ul>
      )}
    </div>
  );
}
