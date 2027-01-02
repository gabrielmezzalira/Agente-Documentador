"""Retrato da situação: o modelo escreve, o código confere. Nenhum retrato é editado ou apagado depois de gravado."""
from __future__ import annotations

import re
from datetime import datetime
from uuid import uuid4

from models.cs_agente import Eixo, Fonte, Melhoria, Mudanca, Reconhecimento, RetratoGerado, RetratoSituacao
from services.cs_agente import comum, contexto, modelo
from services.cs_agente.comum import Delimitador, corte
from services.cs_agente.contexto import Contexto

COLUNAS = "id, project_id, gatilho, gerado_em, fase, retrato, hash_entrada, modelo, input_tokens, output_tokens, cost_usd"
MAX_LISTA = 6

SISTEMA = """Você escreve o retrato da situação de um projeto para a Head de Customer Success do CITi. Ela acompanha cerca de 15 projetos e pode ter 5 minutos antes de uma reunião com o cliente. Seja curto, específico e útil para essa conversa.

Regras:
1. Use somente o que está no contexto. Cada fato traz o código da sua fonte, como [F3]. Toda afirmação em eixos, o_que_mudou, reconhecer e melhorar precisa do código da fonte. Sem fonte, não afirme: registre em lacunas.
2. Os números vêm prontos. Não recalcule, não arredonde de outro jeito e não invente nenhum.
3. A fase vem pronta. Não a altere nem sugira outra.
4. {cerca}
5. Nunca cite nota, média, pontuação ou avaliação de uma pessoa. Críticas são sempre ao squad ou ao processo, sem nomes. Em reconhecer, pode citar o nome de quem fez uma entrega específica.
6. Se a saúde marcada pelo gerente contradiz os números ou o que o cliente disse, registre em divergencias.
7. "Surgiu na sprint" às vezes é só o jeito de preencher. Não conclua que o escopo cresceu só por esse número.
8. Aprovação no DocuData é feita pelo CITi. Nunca a trate como aceite do cliente.
9. Falta de registro é informação: registre em lacunas e, se for repetida, também em melhorar.
10. Não repita o retrato anterior. Em o_que_mudou, diga só o que mudou desde ele. Sem retrato anterior, deixe a lista vazia.
11. A definição de sucesso do cliente tem lugar próprio na tela. Não a escreva em nenhum campo. Se uma entrega se afasta dela, registre o fato em pontos_de_atencao, sem reescrever a definição.
12. Task parada sem motivo registrado: diga o que ela entrega e o que falta nela, e sugira em pontos_de_atencao perguntar a causa. Nunca deduza a causa.
13. Mudança de escopo só existe se a Head de CS confirmou. Não acuse nada de estar fora do escopo por conta própria.
14. Português do Brasil, sem jargão, frases de até 25 palavras. Não escreva os códigos das fontes dentro dos textos.
15. Leia todas as transcrições e documentos do bloco próprio, inclusive os do tipo outro, e escolha o que muda a conversa com o cliente. Nesta ordem: o que o cliente elogiou, reclamou ou pediu; compromissos e pendências em aberto; riscos para prazo ou escopo; troca de pessoas no projeto.
16. Repasse de feedback e passagem de gerência valem como fonte sobre o cliente e o squad. Diga que é um relato, e não uma fala direta, quando isso importar.
17. Compare as datas. O registro mais recente prevalece, e uma pendência antiga que outro registro mostra resolvida não entra. Se não der para saber, sugira confirmar em pontos_de_atencao.
18. A história no projeto de Produto explica a origem do projeto. Não trate pendência de lá como atual, a menos que um registro deste projeto a confirme.
19. Com contrato de escopo aberto, entrega nova combinada no período é demanda normal do projeto, não mudança de escopo.

Campos:
- situacao_atual: 3 a 5 frases, começando pelo mais importante. Se houver feedback do cliente, ele aparece aqui, junto da pendência aberta de maior impacto.
- eixos: prazo e escopo partem dos números calculados; dependencias, da Planning e das pendências dos documentos; relacionamento, das Reviews, das transcrições com o cliente e dos documentos que relatam o feedback dele. Sem informação, use sem_dados.
- reconhecer e melhorar: no máximo 4 itens cada, com a evidência. quem_cobrar normalmente é o gerente.
- pontos_de_atencao: o que ela deveria perguntar na próxima reunião, no máximo 5.
"""


def ultimo(client, project_id: str) -> dict | None:
    linhas = client.table(comum.RETRATOS).select(COLUNAS).eq("project_id", project_id).order("gerado_em", desc=True).limit(1).execute().data
    return linhas[0] if linhas else None


def _resolver(codigos, fontes: dict[str, dict]) -> list[Fonte]:
    """Códigos citados pelo modelo que existem mesmo no contexto."""
    texto = " ".join(codigos) if isinstance(codigos, list) else codigos or ""
    return [Fonte(**fontes[c]) for c in dict.fromkeys(re.findall(r"F\d+", texto)) if c in fontes]


def _limpo(texto: str, limite: int = 500) -> str:
    """Sem os códigos de fonte que escaparem para dentro do texto."""
    return corte(re.sub(r"\s*[\[(]F\d+(?:\s*[,;e]\s*F\d+)*[\])]", "", texto or ""), limite)


def compor(gerado: RetratoGerado, ctx: Contexto, anterior: dict | None) -> RetratoSituacao:
    """Afirmação sem fonte válida sai. Fase, próximas reuniões, divergências e faltas conhecidas entram por código."""
    eixos = {}
    for nome in ("prazo", "escopo", "dependencias", "relacionamento"):
        e = getattr(gerado.eixos, nome)
        fontes = _resolver(e.fontes, ctx.fontes)
        eixos[nome] = Eixo(estado=e.estado if fontes else "sem_dados", motivo=_limpo(e.motivo, 300) if fontes else "", fontes=fontes)

    def com_fonte(itens, montar):
        return [montar(i, f[0]) for i in itens if i.texto.strip() and (f := _resolver(i.fonte, ctx.fontes))][:MAX_LISTA]

    mudou = com_fonte(gerado.o_que_mudou, lambda i, f: Mudanca(texto=_limpo(i.texto), fonte=f)) if anterior else []
    desde = comum.dt(anterior["gerado_em"]) if anterior else None
    confirmadas = [Mudanca(texto=f"Mudança de escopo confirmada: {p['pergunta'].split(' não aparece')[0]}.",
                           fonte=Fonte(tipo="pergunta", id=p["id"], data=comum.dia_local(p["respondida_em"]), rotulo="Resposta da Head de CS"))
                   for p in ctx.respostas if p["tipo"] == "possivel_fora_escopo" and p["estado"] == "confirmada" and (desde is None or comum.dt(p["respondida_em"]) > desde)]
    reconhecer = com_fonte(gerado.reconhecer, lambda i, f: Reconhecimento(texto=_limpo(i.texto), evidencia=_limpo(i.evidencia), fonte=f))
    melhorar = com_fonte(gerado.melhorar, lambda i, f: Melhoria(texto=_limpo(i.texto), evidencia=_limpo(i.evidencia), fonte=f, quem_cobrar=_limpo(i.quem_cobrar, 120)))
    melhorar = [*melhorar, *(Melhoria(**m) for m in ctx.melhorar)]
    usadas = [*(f for e in eixos.values() for f in e.fontes), *(i.fonte for i in [*confirmadas, *mudou, *reconhecer, *melhorar])]
    return RetratoSituacao(
        situacao_atual=_limpo(gerado.situacao_atual, 1500), fase=ctx.fase, eixos=eixos, o_que_mudou=[*confirmadas, *mudou],
        reconhecer=reconhecer, melhorar=melhorar,
        pontos_de_atencao=comum.sem_repetir([*ctx.atencao, *(_limpo(t, 300) for t in gerado.pontos_de_atencao[:MAX_LISTA])]),
        divergencias=comum.sem_repetir([*ctx.divergencias, *(_limpo(t, 300) for t in gerado.divergencias[:MAX_LISTA])]),
        lacunas=comum.sem_repetir([*ctx.lacunas, *(_limpo(t, 300) for t in gerado.lacunas[:MAX_LISTA])]),
        fontes_usadas=list({(f.tipo, f.id): f for f in usadas}.values()),
    )


def _anterior_em_texto(anterior: dict) -> str:
    r = anterior["retrato"]
    eixos = ", ".join(f"{k}: {v['estado']}" for k, v in r["eixos"].items())
    return f"De {comum.data_br(anterior['gerado_em'])}, fase {anterior['fase']}. {r['situacao_atual']} Eixos: {eixos}."


def gerar(client, projeto: dict, gatilho: str, agora: datetime) -> bool:
    """True se gravou um retrato novo. Sem mudança desde o último, o modelo nem é chamado (menos no botão)."""
    manual = gatilho == "manual"
    ctx = contexto.montar(client, projeto, agora)
    hash_entrada, anterior = ctx.hash(), ultimo(client, projeto["id"])
    if not manual and anterior and anterior["hash_entrada"] == hash_entrada:
        return False
    modelo.exigir_folga(client, projeto["id"], agora, manual=manual)
    cerca = Delimitador()
    partes = [ctx.renderizar(cerca), cerca.cercar("faltas já conhecidas (não precisa repetir)", "\n".join(f"- {t}" for t in ctx.lacunas) or "nenhuma")]
    if anterior:
        partes.append(cerca.cercar("retrato anterior", _anterior_em_texto(anterior)))
    gerado, uso = modelo.chamar(client, projeto["id"], "retrato", RetratoGerado, SISTEMA.format(cerca=cerca.regra()), "\n\n".join(partes), manual=manual)
    if not gerado.situacao_atual.strip():
        raise modelo.RespostaInvalida("retrato")
    try:
        client.table(comum.RETRATOS).insert({
            "id": str(uuid4()), "project_id": projeto["id"], "gatilho": gatilho, "gerado_em": agora.isoformat(), "fase": ctx.fase,
            "retrato": compor(gerado, ctx, anterior).model_dump(), "hash_entrada": hash_entrada, "anterior_id": anterior["id"] if anterior else None, **uso,
        }).execute()
    except Exception as exc:  # noqa: BLE001
        if comum.duplicado(exc):  # outra instância gravou o mesmo
            return False
        raise
    return True
