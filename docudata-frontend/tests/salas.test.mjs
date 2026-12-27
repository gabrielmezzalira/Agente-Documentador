import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";

// O CI roda em Node 20, que não importa .ts: transpila em memória e roda o módulo de verdade.
const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");
const js = ts.transpileModule(ler("lib/salas.ts"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const s = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`);

test("antecedência de 3 dias corridos conta o horário mais próximo", () => {
  assert.equal(s.precisaUrgente("2026-12-28", 3, "2026-12-31T08:00"), false);
  assert.equal(s.precisaUrgente("2026-12-28", 3, "2026-12-30T23:00"), true);
  assert.equal(s.precisaUrgente("2026-12-28", 3, "2027-01-05T08:00", "2026-12-30T08:00"), true);
  assert.equal(s.precisaUrgente("2026-12-28", 3, "2027-01-05T08:00", ""), false);
  assert.equal(s.diasEntre("2026-12-31", "2027-01-03T10:00"), 3);
});

test("mais de 3 horas só a partir do minuto seguinte", () => {
  assert.equal(s.passaDoMaximo("2026-12-31T14:00", "2026-12-31T17:00", 3), false);
  assert.equal(s.passaDoMaximo("2026-12-31T14:00", "2026-12-31T17:01", 3), true);
});

test("com quem falar segue a hierarquia", () => {
  assert.equal(s.liderancaDireta("operacional", false, ["Gil", "Lia"]), "Gil ou Lia (gerência do projeto)");
  assert.equal(s.liderancaDireta("gerente", true, ["Gil"]), "líder");
  assert.equal(s.liderancaDireta("lider", true, []), "CTO");
  assert.equal(s.liderancaDireta("operacional", false, []), "líder");
  for (const cargo of ["operacional", "gerente", "lider", "owner"]) assert.equal(s.liderancaDireta(cargo, false, null), "CTO ou COO");
});

test("horário por extenso não muda com o fuso de quem lê", () => {
  assert.equal(s.horarioPorExtenso("2026-12-31T14:00", "2026-12-31T15:30"), "quinta-feira, 31 de dezembro de 2026, das 14:00 às 15:30");
  assert.equal(s.agoraEmBrasilia(new Date("2027-01-01T01:30:00Z")), "2026-12-31T22:30");
});

test("cada pedido em um só bloco; urgentes primeiro, depois o mais próximo", () => {
  const p = (id, extra) => ({ id, respondo_como: null, meu: false, urgente: false, inicio: "2027-01-10T10:00", alt_inicio: null, ...extra });
  const r = s.separarPedidos([
    p("longe", { respondo_como: "gerente" }),
    p("perto", { respondo_como: "gerente", alt_inicio: "2027-01-02T10:00" }),
    p("urgente", { respondo_como: "diretoria", urgente: true, meu: true }),
    p("meu", { meu: true }),
    p("outro"),
  ]);
  assert.deepEqual(r.responder.map((x) => x.id), ["urgente", "perto", "longe"]);
  assert.deepEqual([r.meus.map((x) => x.id), r.outros.map((x) => x.id)], [["meu"], ["outro"]]);
});

test("horário passado só conta sem resposta e sem nenhum horário por vir", () => {
  const agora = "2027-01-05T12:00", p = { status: "aguardando_gerente", inicio: "2027-01-04T10:00", alt_inicio: null };
  assert.equal(s.horarioPassou(p, agora), true);
  assert.equal(s.horarioPassou({ ...p, alt_inicio: "2027-01-06T10:00" }, agora), false);
  assert.equal(s.horarioPassou({ ...p, status: "aprovado" }, agora), false);
});

test("menu: Salas depois de Meu backlog, para todos menos Operações", () => {
  const nav = ler("components/shell/navItems.ts");
  assert.match(nav, /cargo && cargo !== "operacoes"\) items\.push\(\{ href: "\/salas"/);
  assert.match(nav, /"\/backlog", "\/salas"\]/);
  assert.match(nav, /prefixo: "\/salas", titulo: "Salas"/);
  assert.match(ler("components/shell/ChooserHeader.tsx"), /"\/backlog", "\/salas"\]/);
});

test("tela e modais: quem responde vem do servidor, conflito de sala e erros à vista", () => {
  const pagina = ler("salas/page.tsx"), resposta = ler("components/salas/ResponderSalaModal.tsx"), pedido = ler("components/salas/PedirSalaModal.tsx");
  for (const t of ["Para responder", "Meus pedidos", "Outros pedidos", "Horário já passou", "Urgente", 'href="/perfil"']) assert.ok(pagina.includes(t), t);
  for (const t of ["sala_ocupada", "Usar o alternativo", "<datalist", "onDesatualizado()"]) assert.ok(resposta.includes(t), t);
  for (const t of ["É urgente", "liderancaDireta(", "dados.hoje", "<ErrorNotice"]) assert.ok(pedido.includes(t), t);
  for (const f of [pagina, resposta, pedido]) assert.doesNotMatch(f, /#[0-9a-fA-F]{3,6}\b|\bfetch\(|dangerouslySetInnerHTML/);
  const api = ler("lib/api.ts");
  for (const t of ["`${API}/salas${caminho}`", "/encaminhar", "/recusar", "/aprovar", "/cancelar", "pode_pedir", "posso_cancelar", "salas_usadas", "respondo_como"]) assert.ok(api.includes(t), t);
  for (const f of [api, resposta]) assert.doesNotMatch(f, /mesmo_ocupada|Reservar mesmo assim/);
});

test("projeto é opcional e o cancelamento pede confirmação", () => {
  const pagina = ler("salas/page.tsx"), pedido = ler("components/salas/PedirSalaModal.tsx"), cancelar = ler("components/salas/CancelarSalaModal.tsx");
  for (const t of ['<option value="">Sem projeto</option>', "project_id: projeto?.id ?? null", "dados.pode_pedir", "vai direto para a diretoria"]) assert.ok(pedido.includes(t), t);
  for (const t of ["dados?.pode_pedir", "p.posso_cancelar", "<CancelarSalaModal", '"Sem projeto"']) assert.ok(pagina.includes(t), t);
  for (const t of ["<Modal", "Quer mesmo cancelar", "cancelarPedidoSala(pedido.id)", "será liberada", "onDesatualizado()"]) assert.ok(cancelar.includes(t), t);
  assert.doesNotMatch(cancelar, /#[0-9a-fA-F]{3,6}\b|\bfetch\(/);
  assert.equal(s.ETAPAS.cancelado, "Cancelado");
  assert.equal(s.horarioPassou({ status: "cancelado", inicio: "2027-01-01T10:00", alt_inicio: null }, "2027-01-02T10:00"), false);
});

test("CTO e COO reservam direto, em um modal próprio", () => {
  const pagina = ler("salas/page.tsx"), modal = ler("components/salas/ReservarSalaModal.tsx"), cancelar = ler("components/salas/CancelarSalaModal.tsx");
  for (const t of ["dados?.pode_reservar", ">Reservar sala</Button>", "<ReservarSalaModal", '"Minhas reservas"', "Reservado por ", "!p.reserva_direta && <p style={linha}>Aprovado", '"Cancelar reserva"']) assert.ok(pagina.includes(t), t);
  for (const t of ["<Modal", "reservarSala(", "<CamposDeHorario", "<datalist", "dados.salas_usadas", "sala_ocupada", "dados.hoje", "passaDoMaximo(", "<ErrorNotice"]) assert.ok(modal.includes(t), t);
  for (const t of ["pedido.reserva_direta", '"Cancelar reserva"', "uma nova reserva"]) assert.ok(cancelar.includes(t), t);
  for (const t of ["pode_reservar", "reserva_direta", 'chamarSalas("/reservas"']) assert.ok(ler("lib/api.ts").includes(t), t);
  assert.doesNotMatch(modal, /#[0-9a-fA-F]{3,6}\b|\bfetch\(|dangerouslySetInnerHTML|projeto|urgente|alternativo/i);
});
