// Datas da agenda: texto "AAAA-MM-DDTHH:MM" no horário de Brasília, como o servidor manda.
const dois = (n: number) => String(n).padStart(2, "0");

export const diaDe = (d: Date) => `${d.getFullYear()}-${dois(d.getMonth() + 1)}-${dois(d.getDate())}`;
export const momentoDe = (d: Date) => `${diaDe(d)}T${dois(d.getHours())}:${dois(d.getMinutes())}`;

export function somarDias(dia: string, n: number): string {
  const [a, m, d] = dia.slice(0, 10).split("-").map(Number);
  return diaDe(new Date(a, m - 1, d + n));
}

export function somarMinutos(momento: string, n: number): string {
  const d = new Date(momento);
  d.setMinutes(d.getMinutes() + n);
  return momentoDe(d);
}

const FORMATO = new Intl.DateTimeFormat("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
const porExtenso = (momento: string) => FORMATO.format(new Date(`${momento.slice(0, 10)}T00:00`));

/** "qua., 30/12/2026, 14:30 às 15:00" */
export function periodo(e: { inicio: string; fim: string; dia_inteiro: boolean }): string {
  const [d1, h1] = e.inicio.split("T"), [d2, h2] = e.fim.split("T");
  if (e.dia_inteiro) return d1 === d2 ? `${porExtenso(d1)}, dia inteiro` : `${porExtenso(d1)} a ${porExtenso(d2)}`;
  return d1 === d2 ? `${porExtenso(d1)}, ${h1} às ${h2}` : `${porExtenso(d1)}, ${h1} a ${porExtenso(d2)}, ${h2}`;
}
