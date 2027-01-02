import type { DocumentoContrato, Project, Subarea, TipoDocumentoContrato } from "./api";

export const TIPOS_CONTRATO: TipoDocumentoContrato[] = ["contrato", "prd"];
export const ROTULO_CONTRATO: Record<TipoDocumentoContrato, string> = { contrato: "Contrato", prd: "PRD" };

/** O que o formulário exige por área. Espelha `documentos_obrigatorios` de services/perfil_projeto.py, que é quem
 *  decide: antes de criar ainda não existe projeto para o servidor devolver o perfil. */
export const OBRIGATORIOS_NA_CRIACAO: Record<Subarea, TipoDocumentoContrato[]> = {
  dados: ["contrato", "prd"],
  dev: ["contrato"],
  pta: [],
};

// Teto por arquivo do plano gratuito do Supabase. O envio vai em partes (lib/api.ts), porque o proxy do Vercel aceita só 4,5 MB.
export const ARQUIVO_MAX_MB = 50;
export const ARQUIVO_MAX_BYTES = ARQUIVO_MAX_MB * 1024 * 1024;
export const ARQUIVO_TIPOS = ".pdf,.docx,.txt,.md";

/** Aviso antes de enviar. O servidor confere de novo, pelo conteúdo. */
export function erroDoArquivo(f: File): string | null {
  if (!/\.(pdf|docx|txt|md)$/i.test(f.name)) return "Formato não suportado. Use PDF, DOCX, TXT ou MD.";
  if (f.size > ARQUIVO_MAX_BYTES) return `O arquivo passa de ${ARQUIVO_MAX_MB} MB. Envie uma versão mais leve.`;
  if (f.size === 0) return "O arquivo está vazio.";
  return null;
}

export function tamanhoArquivo(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

/** Obrigatórios da área que o projeto ainda não tem. `docs` nulo = ainda carregando ou não ativado no servidor.
 *  `semPrd`: projeto marcado como sem PRD, que por isso não é cobrado. */
export function documentosPendentes(project: Project, docs: DocumentoContrato[] | null, semPrd = false): TipoDocumentoContrato[] {
  if (!docs) return [];
  return (project.perfil?.documentos_obrigatorios ?? []).filter((t) => !(semPrd && t === "prd") && !docs.some((d) => d.tipo === t && d.atual));
}
