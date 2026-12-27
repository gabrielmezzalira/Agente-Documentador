import type { Cargo } from "./api";

/** CTO e COO: veem o que o líder vê (menos a PTA) e não alteram nada. */
export const ehDiretoria = (cargo?: Cargo) => cargo === "cto" || cargo === "coo";
/** Diretoria e Operações: perfis que só observam. */
export const ehObservador = (cargo?: Cargo) => ehDiretoria(cargo) || cargo === "operacoes";
/** Quem abre as telas de liderança (ler; gravar depende de podeGerir). */
export const veLideranca = (cargo?: Cargo) => cargo === "owner" || cargo === "lider" || ehDiretoria(cargo);
/** Quem altera o projeto como gestão. */
export const podeGerir = (cargo?: Cargo) => cargo === "owner" || cargo === "lider" || cargo === "gerente";
