"use client";

import { EmptyState, PageHeader } from "../components/ds";

/** Dashboard de CS: aba criada, conteúdo a idealizar e prototipar antes de integrar. */
export default function CsDashboardPage() {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader eyebrow="CS" title="Dashboard" />
      <EmptyState>Em construção.</EmptyState>
    </div>
  );
}
