"""Carrega o projeto "Discovery US Radioproteção" no DocuData pela API do próprio DocuData.

Os dados vêm de scripts/dados/us_rad.json (lista aprovada em 21/12/2026: painel Discovery
US Radioproteção e protótipo do US Rad). Nada é escrito direto no banco.

Uso:
    DOCUDATA_API_URL=https://<backend>  DOCUDATA_SESSION=<cookie docudata_session de quem é gerente> \\
        python scripts/carregar_us_rad.py            # só confere e mostra o que faria
    ... python scripts/carregar_us_rad.py --aplicar  # grava

Regras:
- Só grava se o projeto existir, for de Produto, estiver vazio (sem sprints nem entregáveis) e a
  visão de Produto responder (migração v30 aplicada). Rodar duas vezes não duplica: a 2ª para.
- Equipe: Vivian, Gabriela e Matheus, que já precisam estar no projeto. Ludmilla não entra.
- Tasks da Ludmilla: nascem com a Gabriela (o modo ATRIBUICAO exige alguém) e logo depois
  ficam sem responsável ("[a preencher]").
- Pontos: o classificador do DocuData dá (não manda nivel_gerente).
- E-mail: as tasks nascem com avisar_atribuicao=false e, no fim, vai um e-mail por pessoa
  com a lista das tasks dela (POST /tasks/avisar-atribuicoes). Requer o backend desta branch.
- O cookie nunca é impresso.
- Se parar no meio, os IDs do que já foi criado ficam em scripts/dados/us_rad_criado.json
  (fora do git) e a 2ª rodada recusa, porque o projeto não está mais vazio. Para retomar,
  use --continuar: ele lê esses IDs, confere que batem com o banco e cria só o que falta.
- Task sem descrição recebe "Entregável Fxx: <título do entregável>.", porque o
  classificador recusa task sem descrição nem checklist.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

DADOS = Path(__file__).parent / "dados" / "us_rad.json"


class Parar(Exception):
    pass


class Api:
    def __init__(self, cliente: httpx.Client):
        self.c = cliente

    def _r(self, metodo: str, rota: str, **kw):
        r = self.c.request(metodo, rota, **kw)
        if r.status_code >= 400:
            detalhe = r.text[:300]
            raise Parar(f"{metodo} {rota} → {r.status_code}: {detalhe}")
        return r.json() if r.content else None

    def get(self, rota, **kw):
        return self._r("GET", rota, **kw)

    def post(self, rota, corpo):
        return self._r("POST", rota, json=corpo)

    def patch(self, rota, corpo):
        return self._r("PATCH", rota, json=corpo)

    def put(self, rota, corpo):
        return self._r("PUT", rota, json=corpo)


def conferir(api: Api, d: dict, feito: dict | None = None) -> dict[str, str]:
    """Confere tudo antes de gravar. Devolve {nome: operacional_id} da equipe.
    Com `feito` (--continuar), em vez de exigir projeto vazio exige que o que existe
    seja exatamente o que a rodada anterior criou."""
    pid = d["project_id"]
    projeto = api.get(f"/projects/{pid}")
    if (projeto.get("perfil") or {}).get("visao") != "produto":
        raise Parar("O projeto não é de Produto")
    sprints = {s["id"] for s in api.get(f"/projects/{pid}/sprints") or []}
    funcs = {f["id"] for f in api.get("/funcionalidades", params={"project_id": pid}) or []}
    if feito is None:
        if sprints:
            raise Parar("O projeto já tem sprints: a carga só roda em projeto vazio")
        if funcs:
            raise Parar("O projeto já tem entregáveis: a carga só roda em projeto vazio")
    else:
        if sprints != set(feito.get("sprints", {}).values()) or len(sprints) != len(d["sprints"]):
            raise Parar("As sprints do projeto não batem com us_rad_criado.json: não dá para continuar")
        if funcs != set(feito.get("entregaveis", {}).values()) or len(funcs) != len(d["entregaveis"]):
            raise Parar("Os entregáveis do projeto não batem com us_rad_criado.json: não dá para continuar")
    try:
        api.get(f"/produto/projetos/{pid}")
    except Parar as exc:
        raise Parar(f"A visão de Produto não respondeu (a migração v30 foi aplicada?): {exc}")
    ops = api.get(f"/operacionais/projects/{pid}")
    por_nome = {}
    for nome in d["equipe"]:
        # Por qualquer palavra do nome: no banco a Gabriela é "Maria Gabriela Heleno".
        achados = [o for o in ops if nome.lower() in (o.get("nome") or "").lower().split()]
        if len(achados) != 1:
            raise Parar(f"{nome}: esperava 1 operacional no projeto, achei {len(achados)}")
        por_nome[nome] = achados[0]["id"]
    if any((o.get("nome") or "").lower().startswith("ludmilla") for o in ops):
        raise Parar("Ludmilla está na equipe do projeto, e não deveria")
    return por_nome


def descricao_da_task(t: dict, d: dict) -> str:
    if t["descricao"]:
        return t["descricao"]
    ent = next(e for e in d["entregaveis"] if e["codigo"] == t["entregavel"])
    return f"Entregável {ent['codigo']}: {ent['titulo']}."


def carregar(api: Api, d: dict, ops: dict[str, str], feito: dict, nivel: int | None = None) -> dict:
    """Grava na ordem. `feito` vai sendo preenchido, para saber o que já existe se parar no meio.
    Se `feito` já vem com sprints e entregáveis (--continuar), pula até as tasks que faltam."""
    if feito.get("sprints") and feito.get("entregaveis"):
        return _carregar_tasks_e_resto(api, d, ops, feito, nivel)
    pid = d["project_id"]
    feito.update({"sprints": {}, "entregaveis": {}, "tasks": {}})

    api.patch(f"/projects/{pid}/contrato", d["contrato"])
    api.patch(f"/produto/projetos/{pid}", d["projeto"])
    for link in d["links"]:
        api.put(f"/produto/projetos/{pid}/links", link)
    for item in d["combinados"]:
        api.post(f"/produto/projetos/{pid}/combinados", item)
    for item in d["sistemas"]:
        api.post(f"/produto/projetos/{pid}/sistemas", {k: v for k, v in item.items() if v is not None})

    # Sprints antes dos entregáveis: criar entregável replaneja as sprints do escopo.
    for s in d["sprints"]:
        sp = api.post(f"/projects/{pid}/sprints", {"numero": s["numero"], "iniciada": s["iniciada"]})
        feito["sprints"][s["numero"]] = sp["id"]
        api.patch(f"/produto/sprints/{sp['id']}", {"nome": s["nome"], "qtd_semanas": s["qtd_semanas"]})
        for ck in s["checklist"]:
            item = api.post(f"/produto/sprints/{sp['id']}/checklist", {"texto": ck["texto"]})
            if ck["feito"]:
                api.patch(f"/produto/checklist/{item['id']}", {"feito": True})

    for e in d["entregaveis"]:
        f = api.post("/funcionalidades", {
            "project_id": pid, "id_funcional": e["codigo"], "titulo": e["titulo"],
            "criterios_aceite": [e["pronto_quando"]], "responsavel": e["responsavel"],
            "sprint_alvo": str(e["sprint"]),
        })
        feito["entregaveis"][e["codigo"]] = f["id"]
        api.patch(f"/produto/entregaveis/{f['id']}", {"prazo": e["prazo"]})

    return _carregar_tasks_e_resto(api, d, ops, feito, nivel)


def _carregar_tasks_e_resto(api: Api, d: dict, ops: dict[str, str], feito: dict, nivel: int | None = None) -> dict:
    pid = d["project_id"]
    feito.setdefault("tasks", {})
    provisorio = ops[d["responsavel_provisorio"]]
    # Task que já existe no projeto (pelo título, únicos nos dados) e não está em `feito`:
    # foi criada mas a resposta se perdeu (queda de conexão). Reaproveita e refaz os
    # passos seguintes, que podem ser repetidos sem duplicar.
    existentes = {t["titulo"]: t["id"] for t in api.get("/tasks", params={"project_id": pid}) or []}
    for t in d["tasks"]:
        if t["painel"] in feito["tasks"]:
            continue
        dono = [ops[n] for n in t["responsaveis"]] or [provisorio]
        corpo = {
            "project_id": pid, "titulo": t["titulo"], "funcionalidade_id": feito["entregaveis"][t["entregavel"]],
            "sprint_id": feito["sprints"][t["sprint"]], "operacional_id": dono[0],
            "coluna_kanban": t["coluna"], "avisar_atribuicao": False,
            "descricao": descricao_da_task(t, d),
        }
        if nivel is not None:  # --nivel: como o gerente escolhendo; não chama o classificador
            corpo["nivel_gerente"] = nivel
        tid = existentes.get(t["titulo"]) or api.post("/tasks", corpo)["id"]
        api.patch(f"/produto/tasks/{tid}", {"prazo": t["prazo"], "depende_cliente": t["depende_cliente"]})
        if len(dono) > 1:
            api.put(f"/produto/tasks/{tid}/responsaveis", {"operacionais": dono})
        if t["responsavel_a_preencher"]:
            api.patch(f"/tasks/{tid}", {"operacional_id": None})
        # Só entra em `feito` com todos os passos feitos; salva a cada task.
        feito["tasks"][t["painel"]] = tid
        _guardar(feito, silencioso=True)

    for i, ev in enumerate(d["eventos"]):
        if i < feito.get("eventos", 0):
            continue
        api.post(f"/produto/projetos/{pid}/eventos", {k: v for k, v in ev.items() if v is not None})
        feito["eventos"] = i + 1
        _guardar(feito, silencioso=True)

    aviso = api.post("/tasks/avisar-atribuicoes", {"project_id": pid, "task_ids": list(feito["tasks"].values())})
    feito["emails"] = aviso.get("enviados", [])
    return feito


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--aplicar", action="store_true", help="grava de verdade (sem isto, só confere)")
    p.add_argument("--continuar", action="store_true", help="retoma a partir de us_rad_criado.json")
    p.add_argument("--nivel", type=int, choices=(1, 2, 3, 5),
                   help="nível das tasks novas, sem passar pelo classificador (mais rápido)")
    args = p.parse_args(argv)
    url, sessao = os.environ.get("DOCUDATA_API_URL"), os.environ.get("DOCUDATA_SESSION")
    if not url or not sessao:
        print("Defina DOCUDATA_API_URL e DOCUDATA_SESSION", file=sys.stderr)
        return 2
    d = json.loads(DADOS.read_text(encoding="utf-8"))
    with httpx.Client(base_url=url, cookies={"docudata_session": sessao}, timeout=120) as c:
        api = Api(c)
        feito: dict = {}
        criado = DADOS.with_name("us_rad_criado.json")
        if args.continuar:
            if not criado.exists():
                print("Sem scripts/dados/us_rad_criado.json: nada para continuar", file=sys.stderr)
                return 2
            feito = json.loads(criado.read_text(encoding="utf-8"))
            # O JSON guarda as chaves das sprints como texto ("1"); os dados usam número.
            feito["sprints"] = {int(k): v for k, v in feito.get("sprints", {}).items()}
        try:
            ops = conferir(api, d, feito if args.continuar else None)
            if args.continuar:
                faltam = [t for t in d["tasks"] if t["painel"] not in feito.get("tasks", {})]
                print(f"Conferido para continuar: equipe {', '.join(ops)}. Faltam {len(faltam)} tasks, "
                      f"os {len(d['eventos'])} eventos e os e-mails.")
            else:
                print(f"Conferido: projeto vazio, v30 respondendo, equipe {', '.join(ops)}.")
            if not args.continuar:
                print(f"Vai criar {len(d['sprints'])} sprints, {len(d['entregaveis'])} entregáveis, "
                  f"{len(d['tasks'])} tasks ({sum(t['responsavel_a_preencher'] for t in d['tasks'])} a preencher) "
                  f"e {len(d['eventos'])} eventos.")
            if not args.aplicar:
                print("Nada gravado. Rode com --aplicar para gravar.")
                return 0
            carregar(api, d, ops, feito, args.nivel)
        except (Parar, httpx.HTTPError) as exc:
            print(f"Parou: {exc}", file=sys.stderr)
            _guardar(feito)
            return 1
    _guardar(feito)
    print(f"Pronto. E-mails: {feito['emails']}")
    return 0


def _guardar(feito: dict, silencioso: bool = False) -> None:
    """IDs do que foi criado (fora do git), para conferir ou desfazer à mão se parar no meio."""
    if feito:
        saida = DADOS.with_name("us_rad_criado.json")
        saida.write_text(json.dumps(feito, ensure_ascii=False, indent=1), encoding="utf-8")
        if not silencioso:
            print(f"IDs criados em scripts/dados/{saida.name}")


if __name__ == "__main__":
    sys.exit(main())
