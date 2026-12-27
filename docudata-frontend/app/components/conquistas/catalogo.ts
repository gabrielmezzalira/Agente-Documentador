// Textos das peças do Meu perfil. As regras ficam no servidor (services/conquistas.py) e a descrição
// para o desenho, em TROFEUS-E-MEDALHAS.md. Os ids são os mesmos nos três lugares.
import type { ConquistaDoPerfil } from "../../lib/api";
import type { IconName } from "../shell/Icon";

export interface Peca {
  nome: string;
  comoGanha: string;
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
  "projeto-em-andamento": { nome: "Projeto em andamento", comoGanha: "Projetos em que você está hoje.", icone: "pulse", cor: AZUL, unidade: ["projeto", "projetos"] },
  "projeto-finalizado": { nome: "Projeto finalizado", comoGanha: "Projetos seus que foram entregues ao cliente.", icone: "check", cor: ESMERALDA, trofeu: true, unidade: ["projeto", "projetos"] },
  entregas: {
    nome: "Entregas", comoGanha: "Soma dos seus projetos finalizados.", icone: "star", cor: BRONZE, unidade: ["projeto", "projetos"],
    niveis: [{ valor: 1, nome: "Primeira entrega", cor: BRONZE }, { valor: 3, nome: "Veterano", cor: PRATA }, { valor: 5, nome: "Lenda", cor: OURO }],
  },
  "task-limpa": {
    nome: "Task limpa", comoGanha: "Tasks concluídas sem travar por tempo e sem voltar para correção.", icone: "list", cor: BRONZE, unidade: ["task", "tasks"],
    niveis: [
      { valor: 10, nome: "Task limpa · Bronze", cor: BRONZE }, { valor: 30, nome: "Task limpa · Prata", cor: PRATA },
      { valor: 50, nome: "Task limpa · Ouro", cor: OURO }, { valor: 100, nome: "Task limpa · Esmeralda", cor: ESMERALDA },
    ],
  },
  "top-performance": {
    nome: "Top performance", comoGanha: "Maior nota do squad em um período de duas sprints fechadas.", icone: "trophy", cor: BRONZE, unidade: ["vez", "vezes"],
    niveis: [
      { valor: 1, nome: "Top performance · Bronze", cor: BRONZE }, { valor: 3, nome: "Top performance · Prata", cor: PRATA },
      { valor: 10, nome: "Top performance · Ouro", cor: OURO },
    ],
  },
  gerente: { nome: "Gerente de projeto", comoGanha: "Conduz um projeto.", icone: "briefcase", cor: OURO, soSeGanhou: true },
  head: { nome: "Head", comoGanha: "Lidera ou já liderou a área.", icone: "star", cor: VIOLETA, soSeGanhou: true },
  "tech-lead": { nome: "Tech lead", comoGanha: "Referência técnica do squad.", icone: "plug", cor: AZUL, soSeGanhou: true },
  builder: { nome: "Builder experiente", comoGanha: "Ajuda o squad a construir melhor.", icone: "layers", cor: ESMERALDA, soSeGanhou: true },
  "tech-discovery": { nome: "Tech no Discovery", comoGanha: "É de Tech e participou do Discovery.", icone: "search", cor: VIOLETA, soSeGanhou: true },
  "gerente-tech-produto": { nome: "Gerente de Tech e Produto", comoGanha: "Gerenciou projetos nas duas áreas.", icone: "users", cor: OURO, trofeu: true, soSeGanhou: true },
};

/** O que mostrar de uma conquista. Sem nível alcançado, mostra o primeiro, apagado. */
export function apresentar(c: ConquistaDoPerfil) {
  const peca = PECAS[c.id];
  if (!peca || (peca.soSeGanhou && c.nivel === null)) return null;
  const nivel = peca.niveis?.find((n) => n.valor === (c.nivel ?? c.niveis[0]));
  const contar = (n: number) => `${n} ${peca.unidade![n === 1 ? 0 : 1]}`;
  return {
    nome: nivel?.nome ?? peca.nome,
    arquivo: nivel ? `${c.id}-${nivel.valor}` : c.id,
    icone: peca.icone,
    cor: nivel?.cor ?? peca.cor,
    trofeu: !!peca.trofeu,
    ganhou: c.nivel !== null,
    comoGanha: peca.comoGanha,
    total: peca.unidade && c.total > 0 ? contar(c.total) : null,
    progresso: peca.niveis && c.proximo ? { pct: (c.total / c.proximo) * 100, texto: `${c.total} de ${contar(c.proximo)}` } : null,
  };
}
