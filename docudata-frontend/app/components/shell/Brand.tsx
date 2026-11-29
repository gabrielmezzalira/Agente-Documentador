import { ds } from "../../lib/ds";

/** Marca do DocuData: logo do CITi (branca; escurece no tema claro) e o nome do produto. */
export default function Brand({ size = "md" }: { size?: "md" | "lg" }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/citi-logo.png"
        alt="CITi"
        className="ds-citi-logo"
        style={{ height: size === "lg" ? 30 : 24, width: "auto" }}
      />
      <span aria-hidden="true" style={{ width: 1, height: size === "lg" ? 22 : 18, background: ds.border }} />
      <b style={{ fontSize: size === "lg" ? 18 : 15, letterSpacing: "-0.02em", color: ds.white }}>DocuData</b>
    </span>
  );
}
