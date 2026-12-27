"use client";

import Link from "next/link";
import { useAuth } from "./components/AuthGuard";
import { Chip } from "./components/ds";
import { podeAcessarCs } from "./components/shell/navItems";
import { ehObservador } from "./lib/cargos";
import { ds, cardStyle, labelStyle } from "./lib/ds";

// CS é o 03, ao lado de Produto; PTA vira o 04 e desce para a linha de baixo.
const areas = [
  { slug: "dados", title: "Tech", description: "Projetos de tecnologia: dados, inteligência artificial e desenvolvimento de software.", cta: "Acessar projetos →" },
  { slug: "dev", title: "Produto", description: "Projetos de produto.", cta: "Acessar projetos →" },
  { slug: "cs", title: "CS", description: "Carteira de clientes: histórico e projetos atuais.", cta: "Acessar carteira →" },
  { slug: "pta", title: "PTA", description: "Projetos do processo seletivo do CITi.", cta: "Acessar projetos →" },
] as const;

export default function SubareaSelector() {
  const auth = useAuth();
  const firstName = auth?.nome.trim().split(/\s+/)[0] ?? "";
  const csLiberado = podeAcessarCs(auth?.cargo);
  const observador = ehObservador(auth?.cargo);
  const visiveis = observador ? areas.filter((a) => a.slug !== "pta") : areas;

  return (
    <>
      <section style={{ marginTop: 110, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 20, maxWidth: 780 }}>
        {firstName && <Chip tone="green" dot>Bem-vindo de volta, {firstName}.</Chip>}
        <h1 style={{ fontSize: 76, lineHeight: 1, fontWeight: 700, letterSpacing: "-0.04em", color: ds.white }}>
          Escolha uma <span style={{ color: ds.green }}>subárea.</span>
        </h1>
        <p style={{ fontSize: 18, lineHeight: 1.55, color: ds.muted, textWrap: "pretty" }}>
          {observador
            ? "Os projetos são separados entre Tech e Produto. Você acompanha tudo somente para leitura."
            : "Projetos, buscas e novos cadastros permanecem separados entre Tech, Produto e PTA. CS acompanha a carteira de clientes."}
        </p>
      </section>

      <div style={{ marginTop: 56, display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(max(280px, calc((100% - 40px) / 3)), 1fr))", gap: 20 }}>
        {visiveis.map((subarea, i) => {
          const primary = i === 0;
          const bloqueado = subarea.slug === "cs" && !csLiberado;
          const card = (
              <section
                style={{
                  ...cardStyle,
                  padding: 36,
                  borderRadius: 20,
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                  minHeight: 260,
                  height: "100%",
                  ...(primary ? { background: "rgb(var(--ds-accent-rgb) / 0.06)", borderColor: ds.greenLine } : null),
                }}
              >
                <span style={{ ...labelStyle, color: primary ? ds.green : ds.muted }}>{String(i + 1).padStart(2, "0")}</span>
                <h2 style={{ fontSize: 34, fontWeight: 700, letterSpacing: "-0.03em", color: ds.white }}>{subarea.title}</h2>
                <p style={{ fontSize: 16, lineHeight: 1.55, color: ds.muted, maxWidth: 420, textWrap: "pretty" }}>{subarea.description}</p>
                {/* Abaixo de líder o card de CS só fica mais claro e não abre: sem cadeado, como a pílula do menu. */}
                <span style={{ marginTop: "auto", color: bloqueado ? ds.dim : ds.green, fontSize: 15, fontWeight: 600 }}>{subarea.cta}</span>
              </section>
          );
          if (bloqueado) {
            return <div key={subarea.slug} aria-disabled="true" title="Restrito a líderes" style={{ display: "block", color: "inherit", opacity: 0.55, cursor: "not-allowed" }}>{card}</div>;
          }
          return (
            <Link key={subarea.slug} href={`/${subarea.slug}`} style={{ display: "block", color: "inherit" }}>
              {card}
            </Link>
          );
        })}
      </div>
    </>
  );
}
