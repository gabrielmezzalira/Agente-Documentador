"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/* Folha como no Google Docs: página branca de largura A4 sobre fundo cinza, Arial,
   texto preto. Fica clara mesmo no tema escuro, porque é a cara do documento impresso.
   O reset global zera a tipografia de markdown, então tudo aqui é escopado em .doc-sheet. */
const SHEET_CSS = `
.doc-sheet-canvas { background: #eef0f3; border-radius: 10px; padding: 28px 16px; overflow-x: auto; }
.doc-sheet { background: #fff; color: #202124; max-width: 816px; margin: 0 auto; padding: 72px 88px;
  box-shadow: 0 1px 3px rgba(60,64,67,.15), 0 4px 12px rgba(60,64,67,.12); border-radius: 2px;
  font-family: Arial, "Helvetica Neue", Helvetica, sans-serif; font-size: 14.5px; line-height: 1.6; }
.doc-sheet > :first-child { margin-top: 0; }
.doc-sheet h1 { font-size: 26px; line-height: 1.25; font-weight: 400; color: #000; margin: 0 0 16px; }
.doc-sheet h2 { font-size: 20px; line-height: 1.3; font-weight: 400; color: #000; margin: 26px 0 8px; }
.doc-sheet h3 { font-size: 16px; line-height: 1.35; font-weight: 700; color: #434343; margin: 20px 0 6px; }
.doc-sheet h4, .doc-sheet h5, .doc-sheet h6 { font-size: 14.5px; font-weight: 700; color: #666; margin: 16px 0 4px; }
.doc-sheet p { margin: 0 0 10px; }
.doc-sheet ul, .doc-sheet ol { margin: 0 0 10px; padding-left: 28px; }
.doc-sheet ul { list-style: disc; }
.doc-sheet ul ul { list-style: circle; }
.doc-sheet ol { list-style: decimal; }
.doc-sheet li { margin: 2px 0; }
.doc-sheet li > p { margin: 0; }
.doc-sheet strong { font-weight: 700; }
.doc-sheet em { font-style: italic; }
.doc-sheet a { color: #1155cc; text-decoration: underline; }
.doc-sheet hr { border: 0; border-top: 1px solid #dadce0; margin: 18px 0; }
.doc-sheet blockquote { margin: 0 0 10px; padding: 2px 0 2px 14px; border-left: 3px solid #dadce0; color: #5f6368; }
.doc-sheet code { font-family: "Roboto Mono", ui-monospace, monospace; font-size: 13px; background: #f1f3f4; padding: 1px 4px; border-radius: 3px; }
.doc-sheet pre { background: #f1f3f4; padding: 12px 14px; border-radius: 4px; overflow-x: auto; margin: 0 0 10px; }
.doc-sheet pre code { background: none; padding: 0; }
.doc-sheet table { border-collapse: collapse; width: 100%; margin: 4px 0 14px; font-size: 13.5px; }
.doc-sheet th, .doc-sheet td { border: 1px solid #000; padding: 6px 8px; text-align: left; vertical-align: top; }
.doc-sheet th { font-weight: 700; background: #f3f3f3; }
@media (max-width: 700px) {
  .doc-sheet-canvas { padding: 12px 0; background: none; }
  .doc-sheet { padding: 28px 20px; }
}
`;

export default function DocSheet({ content }: { content: string }) {
  return (
    <div className="doc-sheet-canvas">
      <style>{SHEET_CSS}</style>
      <article className="doc-sheet">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </article>
    </div>
  );
}
