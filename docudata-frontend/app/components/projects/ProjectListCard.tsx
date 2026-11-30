"use client";

import Link from "next/link";
import type { Project, Subarea } from "../../lib/api";
import { cardStyle, ds } from "../../lib/ds";
import Icon from "../shell/Icon";
import { Chip, StatusDot } from "../ds";

const STALE_DAYS = 7;

export function isStale(project: Project): boolean {
  if (project.is_delivered) return false;
  if (!project.last_ingestion_at) return true;
  const diff = Date.now() - new Date(project.last_ingestion_at).getTime();
  return diff > STALE_DAYS * 24 * 60 * 60 * 1000;
}

/** Linha de projeto em andamento: ponto de status, cliente, situação do insumo, data e seta. */
export default function ProjectListCard({ project, subarea }: { project: Project; subarea: Subarea }) {
  const stale = isStale(project);

  return (
    <Link href={`/${subarea}/projects/${project.id}`} className="ds-plrow" style={{ ...cardStyle, display: "grid", alignItems: "center", gap: 24, padding: "16px 20px", transition: "border-color 0.2s" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
        <StatusDot tone={stale ? "amber" : "green"} />
        <div style={{ minWidth: 0 }}>
          <b style={{ display: "block", color: ds.white, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{project.name}</b>
          <small style={{ display: "block", color: ds.green, fontSize: 12.5, marginTop: 2 }}>{project.client}</small>
          {(project.sprint_atual != null || project.gerente_nome) && (
            <small style={{ display: "block", color: ds.muted, fontSize: 12, marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {project.sprint_atual != null && `Sprint ${project.sprint_atual}`}
              {project.sprint_atual != null && project.gerente_nome && " · "}
              {project.gerente_nome}
            </small>
          )}
        </div>
      </div>
      <div className="ds-plrow-desc" style={{ color: ds.muted, fontSize: 13, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{project.description ?? ""}</div>
      <div>{stale ? <Chip tone="amber" dot>Sem insumo há 7 dias</Chip> : <Chip tone="green" dot>Em dia</Chip>}</div>
      <span style={{ fontFamily: ds.fontMono, fontSize: 12.5, color: ds.muted }}>{new Date(project.created_at).toLocaleDateString("pt-BR")}</span>
      <span aria-hidden="true" style={{ color: ds.dim, display: "inline-flex" }}><Icon name="chev" size={15} /></span>
    </Link>
  );
}

/** Projeto entregue: linha compacta com nome, cliente e data. */
export function ProjectMiniRow({ project, subarea }: { project: Project; subarea: Subarea }) {
  return (
    <Link href={`/${subarea}/projects/${project.id}`} className="ds-plmini">
      <span style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
        <Icon name="check" size={15} />
        <b style={{ fontWeight: 500, color: ds.text2, whiteSpace: "nowrap" }}>{project.name}</b>
        <span style={{ color: ds.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{project.client}</span>
      </span>
      <span style={{ fontFamily: ds.fontMono, color: ds.muted }}>{new Date(project.created_at).toLocaleDateString("pt-BR")}</span>
    </Link>
  );
}
