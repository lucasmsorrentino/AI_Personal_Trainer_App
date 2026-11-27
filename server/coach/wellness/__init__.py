"""Bem-estar do treino: o check-in e o fechamento que o app grava no wger.

O app registra o check-in pré-treino (sono, energia, dor) e o fechamento da
sessão (esforço geral, dores) como medições do wger, em quatro categorias
próprias (RF-07/RF-08). Este módulo transforma essas medições em dados de
cada treino:

- :func:`read_wellness` lê as medições pelo gateway e valida o contrato
  (SPEC-005); fora do formato é ignorado e contado, nunca exceção;
- :func:`wellness_by_session` amarra cada medição à sessão do mesmo dia
  local e da mesma rotina;
- :func:`wellness_lines` escreve o texto de cada treino, sem nenhum id.

«Não respondido» é distinto de «sem dor»: sem dor é uma medição de valor 0;
não respondido não tem medição (SPEC-005).
"""

from coach.wellness.models import (
    CheckIn,
    Closing,
    Moment,
    Pain,
    SessionWellness,
    Side,
    WellnessEntry,
    WellnessKind,
    WellnessRead,
)
from coach.wellness.read import read_wellness
from coach.wellness.sessions import wellness_by_session
from coach.wellness.text import wellness_lines

__all__ = [
    "CheckIn",
    "Closing",
    "Moment",
    "Pain",
    "SessionWellness",
    "Side",
    "WellnessEntry",
    "WellnessKind",
    "WellnessRead",
    "read_wellness",
    "wellness_by_session",
    "wellness_lines",
]
