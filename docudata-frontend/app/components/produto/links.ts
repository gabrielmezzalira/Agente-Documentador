// Tipos de link do projeto, na ordem em que aparecem. Produto cadastra no cabeçalho;
// Tech e PTA veem na aba Onboarding. O servidor aceita os mesmos (services/produto/links.py).
import type { TipoLinkProjeto } from "../../lib/api";

export const LINKS_PROJETO: { tipo: TipoLinkProjeto; nome: string; paraQue: string }[] = [
  { tipo: "prd", nome: "PRD", paraQue: "O que construir e por quê" },
  { tipo: "discovery", nome: "Discovery", paraQue: "Entrevistas, achados e conclusões" },
  { tipo: "figjam", nome: "FigJam", paraQue: "Mapas, fluxos e quadros do Discovery" },
  { tipo: "prototipo", nome: "Protótipo", paraQue: "As telas no Figma" },
  { tipo: "business_case", nome: "Business Case", paraQue: "O valor esperado para o cliente" },
  { tipo: "drive", nome: "Drive", paraQue: "Pasta ou arquivo com os materiais" },
  { tipo: "claude", nome: "Projeto do Claude", paraQue: "O projeto com o contexto já carregado" },
];

export const NOME_LINK = Object.fromEntries(LINKS_PROJETO.map((l) => [l.tipo, l.nome])) as Record<TipoLinkProjeto, string>;
