"""Contratos do agente da cronologia do CS: o que o modelo devolve e o que fica guardado.

As classes terminadas em `Gerado` são a saída bruta do modelo. Ela não é confiável: fase, fontes e citações são
conferidas por código (services/cs_agente) antes de virar `RetratoSituacao` ou extração guardada.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Confianca = Literal["alta", "media", "baixa"]
# A mesma escala de ReviewEnrichment.sinal_satisfacao (routers/enrich.py); um teste confere que não divergem.
SinalSatisfacao = Literal[
    "Elogio espontâneo",
    "Neutro / sem sinal",
    "Reclamação pontual, resolvida na própria Review",
    "Reclamação não resolvida ao final da Review",
    "Reclamação recorrente sobre o mesmo tema (2ª vez)",
    "Cliente solicitou reunião de escalonamento",
]
TipoDocumento = Literal["contrato", "proposta", "prd", "repasse_feedback", "outro"]


# ---------------------------------------------------------------- extrações

class Compromisso(BaseModel):
    quem: str = Field(description="Pessoa ou lado (CITi ou cliente) que assumiu")
    o_que: str
    prazo: Optional[str] = Field(default=None, description="Como foi dito, ou null")


class PedidoCliente(BaseModel):
    descricao: str
    parece_fora_do_escopo: bool = False


class Pendencia(BaseModel):
    descricao: str
    responsavel: Optional[str] = None
    prazo: Optional[str] = None


class ExtracaoTranscricao(BaseModel):
    resumo: str = Field(description="3 a 5 frases, só fatos ditos na reunião")
    com_cliente: bool = Field(default=True, description="false se for reunião só do CITi, como a passagem entre gerentes")
    sinal_satisfacao: Optional[SinalSatisfacao] = None
    decisoes: list[str] = Field(default_factory=list)
    compromissos: list[Compromisso] = Field(default_factory=list)
    pedidos_do_cliente: list[PedidoCliente] = Field(default_factory=list)
    preocupacoes_do_cliente: list[str] = Field(default_factory=list)
    elogios: list[str] = Field(default_factory=list)
    riscos_e_pendencias: list[Pendencia] = Field(default_factory=list)
    trechos_evidencia: list[str] = Field(default_factory=list, description="Até 5 citações literais, de até 25 palavras")
    confianca: Confianca = "media"


class ExtracaoOnboarding(BaseModel):
    definicao_sucesso: Optional[str] = Field(default=None, description="O que o cliente considera sucesso, em até 3 frases, ou null")
    como_medir: Optional[str] = None
    cadencia_reunioes: Optional[str] = None
    restricoes_e_expectativas: list[str] = Field(default_factory=list)
    trechos_evidencia: list[str] = Field(default_factory=list, description="Citações literais que sustentam a definição de sucesso")
    confianca: Confianca = "media"


class ItemEscopo(BaseModel):
    descricao: str
    trecho_evidencia: str = ""


class PrazoDocumento(BaseModel):
    marco: str
    data: Optional[str] = Field(default=None, description="AAAA-MM-DD, ou null se não houver data")
    trecho_evidencia: str = ""


class FeedbackCliente(BaseModel):
    """O que o cliente disse, mesmo relatado por outra pessoa num documento."""
    sinal_satisfacao: Optional[SinalSatisfacao] = None
    elogios: list[str] = Field(default_factory=list)
    preocupacoes: list[str] = Field(default_factory=list)
    pedidos: list[str] = Field(default_factory=list)


ModalidadeEscopo = Literal["fechado", "aberto", "nao_identificado"]


class DadosContrato(BaseModel):
    """Como o contrato define o escopo."""
    modalidade_escopo: ModalidadeEscopo = "nao_identificado"
    vigencia_inicio: Optional[str] = Field(default=None, description="AAAA-MM-DD, só se a data estiver escrita")
    vigencia_fim: Optional[str] = Field(default=None, description="AAAA-MM-DD, só se a data estiver escrita")
    duracao_meses: Optional[int] = Field(default=None, description="Só se a duração em meses estiver escrita")
    trecho_evidencia: str = Field(default="", description="Cópia literal do trecho que sustenta a modalidade")


class ExtracaoReferencia(BaseModel):
    resumo: str = Field(description="3 a 5 frases")
    tipo_inferido: TipoDocumento = "outro"
    contrato: Optional[DadosContrato] = Field(default=None, description="Só quando o documento é um contrato")
    itens_de_escopo: list[ItemEscopo] = Field(default_factory=list)
    prazos: list[PrazoDocumento] = Field(default_factory=list)
    condicoes_relevantes: list[str] = Field(default_factory=list)
    pontos_de_atencao: list[str] = Field(default_factory=list)
    data_do_conteudo: Optional[str] = Field(default=None, description="AAAA-MM-DD a que o conteúdo se refere, só se estiver escrita")
    feedback_do_cliente: Optional[FeedbackCliente] = None
    decisoes: list[str] = Field(default_factory=list)
    riscos_e_pendencias: list[Pendencia] = Field(default_factory=list)
    recomendacoes: list[str] = Field(default_factory=list, description="O que o documento pede que alguém faça")
    confianca: Confianca = "media"


class LeituraImagem(BaseModel):
    descricao: str
    texto_visivel: str = ""


class ArquivoClassificado(BaseModel):
    ref: str
    tipo: Literal["contrato", "proposta", "prd", "onboarding", "outro"] = "outro"
    motivo: str = ""


class ClassificacaoArquivos(BaseModel):
    arquivos: list[ArquivoClassificado] = Field(default_factory=list)


class ItemConferido(BaseModel):
    ref: str
    corresponde: bool = Field(description="true se algum item da base de escopo cobre este")
    motivo: str = ""


class ChecagemEscopo(BaseModel):
    itens: list[ItemConferido] = Field(default_factory=list)


# ---------------------------------------------------------------- oportunidades: saída do modelo

class FatoGerado(BaseModel):
    texto: str
    fontes: list[str] = Field(default_factory=list, description="Códigos das fontes, como F3")


TipoSugerido = Literal["projeto", "aditivo", "renovacao", "retainer", "a_definir"]
Impactado = Literal["equipe_operacional", "departamento", "decisor", "empresa_toda"]


class OportunidadeGerada(BaseModel):
    titulo: str = Field(description="Até 8 palavras")
    origem: Literal["pedido_do_cliente", "interpretacao"] = "interpretacao"
    padrao: Literal["1", "2", "3", "4"] = Field(description="1 padrão entre projetos, 2 dor resolvida pela metade, 3 risco não percebido, 4 pedido do cliente")
    fatos: list[FatoGerado] = Field(default_factory=list)
    interpretacao: str = ""
    dor: str = Field(default="", description="Pelo menos 80 caracteres, com detalhe concreto dos registros")
    ganho: str = Field(default="", description="Pelo menos 80 caracteres, com detalhe concreto dos registros")
    oportunidade: str = ""
    pergunta_ao_cliente: str = ""
    tipo_sugerido: TipoSugerido = "a_definir"
    impactados: list[Impactado] = Field(default_factory=list, description="Um ou mais")
    fontes_do_impacto: list[str] = Field(default_factory=list, description="Códigos dos fatos que mostram impacto em decisor ou empresa_toda. Vazio se não houver")
    quem_impacta: Optional[str] = Field(default=None, description="Cargo ou área como está escrito nos registros, ou null")
    confianca: Confianca = "baixa"


class OportunidadesGeradas(BaseModel):
    oportunidades: list[OportunidadeGerada] = Field(default_factory=list, description="No máximo 3. Lista vazia é uma resposta correta")
    lacunas: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- retrato: saída do modelo

Estado = Literal["verde", "amarelo", "vermelho", "sem_dados"]


class EixoGerado(BaseModel):
    estado: Estado = "sem_dados"
    motivo: str = ""
    fontes: list[str] = Field(default_factory=list, description="Códigos das fontes, como F3")


class EixosGerados(BaseModel):
    prazo: EixoGerado = Field(default_factory=EixoGerado)
    escopo: EixoGerado = Field(default_factory=EixoGerado)
    dependencias: EixoGerado = Field(default_factory=EixoGerado)
    relacionamento: EixoGerado = Field(default_factory=EixoGerado)


class MudancaGerada(BaseModel):
    texto: str
    fonte: str = ""


class ReconhecerGerado(BaseModel):
    texto: str
    evidencia: str = ""
    fonte: str = ""


class MelhorarGerado(ReconhecerGerado):
    quem_cobrar: str = ""


class RetratoGerado(BaseModel):
    situacao_atual: str = Field(description="3 a 5 frases; começa pelo mais importante")
    eixos: EixosGerados = Field(default_factory=EixosGerados)
    o_que_mudou: list[MudancaGerada] = Field(default_factory=list)
    reconhecer: list[ReconhecerGerado] = Field(default_factory=list)
    melhorar: list[MelhorarGerado] = Field(default_factory=list)
    pontos_de_atencao: list[str] = Field(default_factory=list)
    divergencias: list[str] = Field(default_factory=list)
    lacunas: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- retrato: o que fica guardado

class Fonte(BaseModel):
    tipo: str
    id: Optional[str] = None
    data: Optional[str] = None
    rotulo: str = ""


class Eixo(BaseModel):
    estado: Estado = "sem_dados"
    motivo: str = ""
    fontes: list[Fonte] = Field(default_factory=list)


class Mudanca(BaseModel):
    texto: str
    fonte: Fonte


class Reconhecimento(BaseModel):
    texto: str
    evidencia: str = ""
    fonte: Fonte


class Melhoria(Reconhecimento):
    quem_cobrar: str = ""


class RetratoSituacao(BaseModel):
    situacao_atual: str
    fase: str
    eixos: dict[str, Eixo]
    o_que_mudou: list[Mudanca] = Field(default_factory=list)
    reconhecer: list[Reconhecimento] = Field(default_factory=list)
    melhorar: list[Melhoria] = Field(default_factory=list)
    pontos_de_atencao: list[str] = Field(default_factory=list)
    divergencias: list[str] = Field(default_factory=list)
    lacunas: list[str] = Field(default_factory=list)
    fontes_usadas: list[Fonte] = Field(default_factory=list)
