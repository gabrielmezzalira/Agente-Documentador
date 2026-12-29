import { Children, type ReactNode } from "react";

/**
 * Linha de uma tabela de formulário. No computador é uma grade e o cabeçalho da tabela nomeia as colunas;
 * no celular os campos ficam um embaixo do outro, cada um com o próprio rótulo (globals.css, ds-linha-form).
 */
export default function LinhaForm({ colunas, rotulos, children }: { colunas: string; rotulos: string[]; children: ReactNode }) {
  return (
    <div className="ds-linha-form" style={{ display: "grid", gridTemplateColumns: colunas, gap: 6, marginBottom: 6 }}>
      {Children.toArray(children).map((campo, i) => (rotulos[i]
        ? <label key={i} className="ds-linha-campo"><span>{rotulos[i]}</span>{campo}</label>
        : campo))}
    </div>
  );
}
