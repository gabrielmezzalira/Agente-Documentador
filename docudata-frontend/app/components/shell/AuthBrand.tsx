import { ds } from "../../lib/ds";
import Brand from "./Brand";

/** Marca das telas de conta (login, cadastro, senha): marca DocuData, como na sidebar. */
export default function AuthBrand({ title }: { title: string }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 18, marginBottom: 28, textAlign: "center" }}>
      <Brand size="lg" />
      <h1 style={{ margin: 0, fontSize: 30, fontWeight: 700, letterSpacing: "-0.03em", color: ds.white }}>{title}</h1>
    </div>
  );
}
