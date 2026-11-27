"""Perfil do atleta em YAML (RF-14; spec § Modelo de dados › Schema próprio do Coach).

O ``profile.yaml`` é a fonte da verdade sobre quem treina: idade, altura,
experiência, objetivos com pesos, filosofia de treino e prioridade da fase
(RF-19, texto livre e opcional), a ênfase do corpo (``enfase``, T-189) e a
agenda (treinos por semana e minutos por sessão; o perfil antigo com a lista
``dias`` ainda carrega), equipamentos, anilhas, restrições e
as sobrescritas opcionais dos limites do T-014. Identificadores (``nome``,
``email``, ``data_nascimento``...) são aceitos no YAML e descartados na carga:
o Coach não guarda nada que identifique o atleta (spec § Privacidade).

Perfil incompleto não é erro de carga: campo ausente fica ``None``/vazio e
aparece em :func:`missing_fields` até o RF-14 fechar a porta do primeiro plano.
"""

from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from coach.domain.rules import BalanceThresholds, BodyEmphasis, PlanLimits
from coach.domain.vocab import BodyRegion, Equipment, Level, Weekday

PesoDeObjetivo = Annotated[int, Field(ge=1, le=5)]
"""Peso de um objetivo: 1 = pouco importante, 5 = muito importante."""

IDADE_MINIMA = 13
IDADE_MAXIMA = 100
ALTURA_CM_MINIMA = 100
ALTURA_CM_MAXIMA = 250
MINUTOS_POR_SESSAO_MINIMO = 15
MINUTOS_POR_SESSAO_MAXIMO = 240
TREINOS_POR_SEMANA_MINIMO = 1
TREINOS_POR_SEMANA_MAXIMO = 7
TREINOS_POR_SEMANA_PADRAO = 3
"""O padrão inicial da spec (§ Estrutura do mesociclo) quando o perfil não diz."""
NOTA_MAXIMA_CARACTERES = 500
TEXTO_LIVRE_MAXIMO_CARACTERES = 500
"""Teto dos textos livres do perfil (filosofia, prioridade da fase), em caracteres."""


class Restricao(BaseModel):
    """Uma restrição ou lesão: a região atingida e uma nota em linguagem simples.

    Com ``bloqueia=True`` (o padrão), a região é proibida: nenhum exercício que a
    carrega entra no plano. Com ``False``, a restrição é só atenção — o exercício
    pode entrar e o cuidado com a região é assunto do prompt do planejador (T-050).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    regiao: BodyRegion = Field(description="Região do corpo atingida.")
    nota: str = Field(
        default="",
        max_length=NOTA_MAXIMA_CARACTERES,
        description="O que evitar, em linguagem simples.",
    )
    bloqueia: bool = Field(
        default=True,
        description=(
            "True: a região é proibida, nada que a carrega entra no plano; "
            "False: só atenção, o prompt cuida da execução e da prevenção."
        ),
    )


class AthleteProfile(BaseModel):
    """Perfil do atleta lido do ``profile.yaml``.

    Tudo o que o primeiro plano exige pode faltar (default ``None``/vazio);
    :func:`missing_fields` diz o que ainda falta. Restrições, exclusões,
    sobrescritas e os textos livres de filosofia e prioridade da fase (RF-19)
    são opcionais de verdade e nunca contam como falta.
    """

    model_config = ConfigDict(extra="ignore", frozen=True)

    idade: int | None = Field(
        default=None, ge=IDADE_MINIMA, le=IDADE_MAXIMA, description="Idade em anos completos."
    )
    altura_cm: int | None = Field(
        default=None,
        ge=ALTURA_CM_MINIMA,
        le=ALTURA_CM_MAXIMA,
        description="Altura em centímetros.",
    )
    experiencia: Level | None = Field(
        default=None, description="Experiência com treino de força."
    )
    objetivos: dict[str, PesoDeObjetivo] = Field(
        default_factory=dict, description="Objetivo em PT-BR → peso de 1 a 5."
    )
    filosofia: str | None = Field(
        default=None,
        description=(
            "Filosofia de treino em texto livre; vale sempre e a IA lê ao planejar (RF-19)."
        ),
    )
    prioridade_atual: str | None = Field(
        default=None,
        description="Prioridade da fase atual em texto livre; muda quando a fase passa (RF-19).",
    )
    enfase: BodyEmphasis = Field(
        default=BodyEmphasis.BALANCED,
        description=(
            "Ênfase do corpo no plano: pernas, tronco ou equilibrado (o padrão, também sem "
            "o campo; T-189)."
        ),
    )
    treinos_por_semana: int = Field(
        default=TREINOS_POR_SEMANA_PADRAO,
        ge=TREINOS_POR_SEMANA_MINIMO,
        le=TREINOS_POR_SEMANA_MAXIMO,
        description=(
            "Treinos por semana que a pessoa espera fazer. Só estima o calendário: o plano é "
            "uma sequência de treinos, e o próximo é o seguinte ao último feito. Sem ele, 3."
        ),
    )
    minutos_por_sessao: int | None = Field(
        default=None,
        ge=MINUTOS_POR_SESSAO_MINIMO,
        le=MINUTOS_POR_SESSAO_MAXIMO,
        description="Duração planejada de cada sessão, em minutos.",
    )
    equipamentos: tuple[Equipment, ...] = Field(
        default=(), description="Equipamentos disponíveis."
    )
    incremento_anilha_kg: float | None = Field(
        default=None, gt=0, description="Menor anilha disponível, em kg."
    )
    incremento_halter_kg: float | None = Field(
        default=None, gt=0, description="Menor salto entre halteres disponíveis, em kg."
    )
    restricoes: tuple[Restricao, ...] = Field(
        default=(), description="Restrições e lesões por região, com nota e a flag ``bloqueia``."
    )
    exercicios_excluidos: tuple[UUID, ...] = Field(
        default=(), description="UUIDs dos exercícios vetados, no catálogo do wger."
    )
    balance_thresholds: BalanceThresholds | None = Field(
        default=None,
        description="Sobrescritas das regras de equilíbrio, campo a campo; ausente = padrão.",
    )
    plan_limits: PlanLimits | None = Field(
        default=None,
        description="Sobrescritas dos limites de estrutura, campo a campo; ausente = padrão.",
    )

    @model_validator(mode="before")
    @classmethod
    def _perfil_antigo_com_dias(cls, dados: Any) -> Any:
        """O perfil antigo traz a lista ``dias``: a contagem dos dias vira os treinos por semana.

        Com ``treinos_por_semana`` também no YAML, vale ele. Dia repetido segue recusado.
        """
        if not isinstance(dados, dict) or "dias" not in dados:
            return dados
        dias = dados["dias"]
        novos = {chave: valor for chave, valor in dados.items() if chave != "dias"}
        if not isinstance(dias, list | tuple):
            raise ValueError("«dias» é uma lista de dias da semana; use «treinos_por_semana»")
        validos = {dia.value for dia in Weekday}
        invalidos = [str(dia) for dia in dias if dia not in validos]
        if invalidos:
            raise ValueError(f"dia inválido em «dias»: {', '.join(invalidos)}")
        semana = [Weekday(dia) for dia in dias]
        if len(set(semana)) != len(semana):
            raise ValueError("valor repetido em «dias»")
        if semana and novos.get("treinos_por_semana") is None:
            novos["treinos_por_semana"] = len(semana)
        return novos

    @field_validator("equipamentos", "exercicios_excluidos")
    @classmethod
    def _sem_valor_repetido(
        cls, valores: tuple[object, ...], info: ValidationInfo
    ) -> tuple[object, ...]:
        if len(set(valores)) != len(valores):
            raise ValueError(f"valor repetido em «{info.field_name}»")
        return valores

    @field_validator("objetivos")
    @classmethod
    def _nome_de_objetivo_preenchido(cls, objetivos: dict[str, int]) -> dict[str, int]:
        for nome in objetivos:
            if not nome.strip():
                raise ValueError("objetivo com nome vazio")
        return objetivos

    @field_validator("filosofia", "prioridade_atual")
    @classmethod
    def _texto_livre_limpo(
        cls, texto: str | None, info: ValidationInfo
    ) -> str | None:
        if texto is None:
            return None
        limpo = texto.strip()
        if not limpo:
            return None
        if len(limpo) > TEXTO_LIVRE_MAXIMO_CARACTERES:
            raise ValueError(
                f"{info.field_name} deve ter no máximo "
                f"{TEXTO_LIVRE_MAXIMO_CARACTERES} caracteres"
            )
        return limpo


CAMPOS_PARA_O_PRIMEIRO_PLANO: tuple[str, ...] = (
    "idade",
    "altura_cm",
    "experiencia",
    "objetivos",
    "minutos_por_sessao",
    "equipamentos",
    "incremento_anilha_kg",
    "incremento_halter_kg",
)
"""O que o RF-14 exige preenchido antes do primeiro plano. Restrições, exclusões
e sobrescritas são opcionais e não entram."""


def missing_fields(profile: AthleteProfile) -> tuple[str, ...]:
    """Os campos que ainda faltam para o primeiro plano; vazia = perfil completo (RF-14)."""
    faltando: list[str] = []
    for campo in CAMPOS_PARA_O_PRIMEIRO_PLANO:
        valor = getattr(profile, campo)
        if valor is None or valor == () or valor == {}:
            faltando.append(campo)
    return tuple(faltando)
