// Textos das peças do Meu perfil. As regras ficam no servidor (services/conquistas.py) e a descrição
// para o desenho, em TROFEUS-E-MEDALHAS.md. Os ids são os mesmos nos três lugares.
import type { ConquistaDoPerfil, ConquistaNova } from "../../lib/api";
import type { IconName } from "../shell/Icon";

export interface Peca {
  nome: string;
  comoGanha: string;
  /** Texto do aviso de conquista. */
  comoGanhou: (nivel: number, projeto: string) => string;
  /** Só do desenho provisório. */
  icone: IconName;
  cor: string;
  trofeu?: boolean;
  /** Peças com níveis: nome e cor de cada um, na ordem. */
  niveis?: { valor: number; nome: string; cor: string }[];
  /** O que é contado, no singular e no plural. */
  unidade?: [string, string];
  /** Função ou passagem específica: só aparece para quem tem. */
  soSeGanhou?: boolean;
}

const [BRONZE, PRATA, OURO, ESMERALDA] = ["#c98a55", "#c3cbc6", "#f2c14e", "#3ee06f"];
const [AZUL, VIOLETA] = ["#7cc4ff", "#b197fc"];

export const PECAS: Record<string, Peca> = {
  "projeto-em-andamento": { nome: "Projeto em andamento", comoGanha: "Projetos em que você está hoje.", comoGanhou: (_, projeto) => `Você entrou no projeto ${projeto}.`, icone: "pulse", cor: AZUL, unidade: ["projeto", "projetos"] },
  "projeto-finalizado": { nome: "Projeto finalizado", comoGanha: "Projetos seus que foram entregues ao cliente.", comoGanhou: (_, projeto) => `O projeto ${projeto} foi entregue ao cliente.`, icone: "check", cor: ESMERALDA, trofeu: true, unidade: ["projeto", "projetos"] },
  entregas: {
    nome: "Entregas", comoGanha: "Soma dos seus projetos finalizados.", icone: "star", cor: BRONZE, unidade: ["projeto", "projetos"],
    comoGanhou: (n) => (n === 1 ? "Seu primeiro projeto foi finalizado." : `Você chegou a ${n} projetos finalizados.`),
    niveis: [{ valor: 1, nome: "Primeira entrega", cor: BRONZE }, { valor: 3, nome: "Veterano", cor: PRATA }, { valor: 5, nome: "Lenda", cor: OURO }],
  },
  "task-limpa": {
    nome: "Task limpa", comoGanha: "Tasks concluídas sem travar por tempo e sem voltar para correção.", icone: "list", cor: BRONZE, unidade: ["task", "tasks"],
    comoGanhou: (n) => `Você concluiu ${n} tasks sem travar por tempo e sem voltar para correção.`,
    niveis: [
      { valor: 10, nome: "Task limpa · Bronze", cor: BRONZE }, { valor: 30, nome: "Task limpa · Prata", cor: PRATA },
      { valor: 50, nome: "Task limpa · Ouro", cor: OURO }, { valor: 100, nome: "Task limpa · Esmeralda", cor: ESMERALDA },
    ],
  },
  "top-performance": {
    nome: "Top performance", comoGanha: "Maior nota do squad em um período de duas sprints fechadas.", icone: "trophy", cor: BRONZE, unidade: ["vez", "vezes"],
    comoGanhou: (n) => `Você teve a maior nota do squad ${n === 1 ? "1 vez" : `${n} vezes`}, em períodos de duas sprints fechadas.`,
    niveis: [
      { valor: 1, nome: "Top performance · Bronze", cor: BRONZE }, { valor: 3, nome: "Top performance · Prata", cor: PRATA },
      { valor: 10, nome: "Top performance · Ouro", cor: OURO },
    ],
  },
  gerente: { nome: "Gerente de projeto", comoGanha: "Conduz um projeto.", comoGanhou: () => "Você é gerente de um projeto de Tech ou Produto.", icone: "briefcase", cor: OURO, soSeGanhou: true },
  head: { nome: "Head", comoGanha: "Lidera ou já liderou a área.", comoGanhou: () => "Você tem ou já teve o cargo de Líder no DocuData.", icone: "star", cor: VIOLETA, soSeGanhou: true },
  "tech-lead": { nome: "Tech lead", comoGanha: "Referência técnica do squad.", comoGanhou: () => "O gerente do projeto marcou você como tech lead no squad.", icone: "plug", cor: AZUL, soSeGanhou: true },
  builder: { nome: "Builder experiente", comoGanha: "Ajuda o squad a construir melhor.", comoGanhou: () => "O gerente do projeto marcou você como builder experiente no squad.", icone: "layers", cor: ESMERALDA, soSeGanhou: true },
  "tech-discovery": { nome: "Tech no Discovery", comoGanha: "É de Tech e participou do Discovery.", comoGanhou: () => "Você trabalhou em um projeto de Tech e participou do Discovery.", icone: "search", cor: VIOLETA, soSeGanhou: true },
  "gerente-tech-produto": { nome: "Gerente de Tech e Produto", comoGanha: "Gerenciou projetos nas duas áreas.", comoGanhou: () => "Você foi gerente em Tech e em Produto.", icone: "users", cor: OURO, trofeu: true, soSeGanhou: true },
};

/** O que o `Desenho` precisa para mostrar a peça em `public/conquistas/` ou o provisório dela. */
export function desenhoDe(id: string, valorDoNivel?: number | null) {
  const peca = PECAS[id];
  const nivel = peca.niveis?.find((n) => n.valor === valorDoNivel);
  return { arquivo: nivel ? `${id}-${nivel.valor}` : id, icone: peca.icone, cor: nivel?.cor ?? peca.cor, trofeu: !!peca.trofeu, nome: nivel?.nome ?? peca.nome };
}

/** Texto e desenho do aviso; `null` se a tela ainda não conhece a peça. */
export function apresentarNova(n: ConquistaNova) {
  const peca = PECAS[n.id];
  return peca ? { ...desenhoDe(n.id, n.nivel), comoGanhou: peca.comoGanhou(n.nivel, n.projeto ?? "") } : null;
}

/** O que mostrar de uma conquista. Sem nível alcançado, mostra o primeiro, apagado. */
export function apresentar(c: ConquistaDoPerfil) {
  const peca = PECAS[c.id];
  if (!peca || (peca.soSeGanhou && c.nivel === null)) return null;
  const contar = (n: number) => `${n} ${peca.unidade![n === 1 ? 0 : 1]}`;
  return {
    ...desenhoDe(c.id, c.nivel ?? c.niveis[0]),
    ganhou: c.nivel !== null,
    comoGanha: peca.comoGanha,
    total: peca.unidade && c.total > 0 ? contar(c.total) : null,
    progresso: peca.niveis && c.proximo ? { pct: (c.total / c.proximo) * 100, texto: `${c.total} de ${contar(c.proximo)}` } : null,
  };
}
