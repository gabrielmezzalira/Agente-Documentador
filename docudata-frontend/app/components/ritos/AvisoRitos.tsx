"use client";
import { useEffect, useState } from "react";
import { getRitos } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button } from "../ds";

/** Lembrete do gerente fora da aba Agenda. Some quando tudo tem registro; erro aqui não atrapalha a página. */
export default function AvisoRitos({ projectId, onVer }: { projectId: string; onVer: () => void }) {
  const [n, setN] = useState(0);
  const [relatorio, setRelatorio] = useState<number | null>(null);
  useEffect(() => {
    let vivo = true;
    getRitos(projectId).then((d) => { if (!vivo) return;
      setN(d.sem_registro);
      setRelatorio(d.itens.find((i) => i.tipo === "relatorio" && (i.status === "pendente" || i.status === "atrasado"))?.sprint ?? null);
    }).catch(() => {});
    return () => { vivo = false; };
  }, [projectId]);
  if (!n && relatorio === null) return null;
  const avisos = [n === 1 ? "1 reunião do projeto está sem registro." : n ? `${n} reuniões do projeto estão sem registro.` : "", relatorio !== null ? `Falta enviar à liderança o relatório da Sprint ${relatorio}.` : ""];
  return (
    <div role="status" style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between", padding: "12px 16px", marginBottom: 16, borderRadius: 12, background: ds.surface2, border: `1px solid ${ds.border}`, fontSize: 13.5, color: ds.text2 }}>
      <span>{avisos.filter(Boolean).join(" ")}</span>
      <Button size="sm" onClick={onVer}>{n ? "Registrar" : "Escrever"}</Button>
    </div>
  );
}
