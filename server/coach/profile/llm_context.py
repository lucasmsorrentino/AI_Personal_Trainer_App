"""Contexto mínimo do perfil para o LLM (RF-14; spec § Camada de IA › Privacidade).

A regra é o mínimo: do perfil, o prompt recebe faixa etária (nunca a idade
crua), experiência, objetivos, agenda, equipamentos, restrições, a ênfase do
corpo (T-189) e os textos livres de filosofia e prioridade da fase (RF-19), que
vão como escritos — então não podem trazer nada que identifique (spec §
Privacidade). Nada que
identifique — nome, e-mail, data de nascimento — sai daqui, e as sobrescritas
de limites são assunto do validador, não do prompt.
"""

from coach.profile.model import AthleteProfile

FAIXAS_ETARIAS: tuple[tuple[int, str], ...] = (
    (13, "13–17"),
    (18, "18–24"),
    (25, "25–34"),
    (35, "35–44"),
    (45, "45–54"),
    (55, "55–64"),
    (65, "65+"),
)
"""Piso de cada faixa e o rótulo que vai ao prompt. A idade crua nunca sai."""


def faixa_etaria(idade: int) -> str:
    """A faixa da idade (ex.: 37 → «35–44»); a última faixa absorve as idades maiores.

    Idade abaixo do piso (13) levanta ``ValueError`` com a idade na mensagem:
    o ``AthleteProfile`` já valida o intervalo, mas a função é pública e nunca
    deve devolver «65+» para criança.
    """
    piso = FAIXAS_ETARIAS[0][0]
    if idade < piso:
        raise ValueError(f"idade {idade} abaixo do mínimo de {piso} anos")
    resultado = FAIXAS_ETARIAS[-1][1]
    for piso, rotulo in FAIXAS_ETARIAS:
        if idade >= piso:
            resultado = rotulo
    return resultado


def to_llm_context(profile: AthleteProfile) -> dict[str, object]:
    """Só o que o LLM pode ver do perfil; o que ainda falta fica de fora.

    As chaves são o vocabulário do prompt (snake_case PT-BR, como o resto do
    domínio). O chamador garante o perfil completo antes do plano (RF-14) com
    ``missing_fields``.
    """
    contexto: dict[str, object] = {}
    if profile.idade is not None:
        contexto["faixa_etaria"] = faixa_etaria(profile.idade)
    if profile.experiencia is not None:
        contexto["experiencia"] = profile.experiencia
    if profile.objetivos:
        contexto["objetivos"] = dict(profile.objetivos)
    if profile.filosofia is not None:
        contexto["filosofia"] = profile.filosofia
    if profile.prioridade_atual is not None:
        contexto["prioridade_atual"] = profile.prioridade_atual
    contexto["enfase"] = profile.enfase
    contexto["treinos_por_semana"] = profile.treinos_por_semana
    if profile.minutos_por_sessao is not None:
        contexto["minutos_por_sessao"] = profile.minutos_por_sessao
    if profile.equipamentos:
        contexto["equipamentos"] = list(profile.equipamentos)
    if profile.restricoes:
        contexto["restricoes"] = [
            {
                "regiao": restricao.regiao,
                "nota": restricao.nota,
                "bloqueia": restricao.bloqueia,
            }
            for restricao in profile.restricoes
        ]
    return contexto
