import { Chip } from "../components/ds";
import type { CsContato } from "../lib/api";

// A partir de 14 dias chama atenção; a partir de 30, atraso.
const DIAS_ATENCAO = 14;
const DIAS_ATRASO = 30;

function diasDesde(data: string): number {
  const h = new Date();
  const hoje = Date.UTC(h.getFullYear(), h.getMonth(), h.getDate());
  return Math.max(0, Math.round((hoje - Date.parse(data)) / 86_400_000));
}

/** Há quantos dias não há contato com o cliente do projeto. */
export function EtiquetaContato({ contato, projeto }: { contato?: CsContato; projeto?: string }) {
  const dias = contato ? diasDesde(contato.data) : null;
  const tom = dias === null ? "neutral" : dias >= DIAS_ATRASO ? "red" : dias >= DIAS_ATENCAO ? "amber" : "green";
  const texto = dias === null ? "Sem registro" : dias === 0 ? "Contato hoje" : `${dias} ${dias === 1 ? "dia" : "dias"} sem contato`;
  return <Chip tone={tom} dot>{projeto ? `${projeto}: ${texto}` : texto}</Chip>;
}
