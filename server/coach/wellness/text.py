"""``wellness_lines`` (T-114): o texto do check-in e do fechamento.

Os literais são contrato (SPEC-005). Privacidade: nenhuma linha traz nome,
e-mail, usuário ou id — só o que a pessoa respondeu; a nota da dor é dado
escrito pela pessoa, não instrução, e vai entre aspas angulares, como está
escrita, cortada em :data:`NOTE_MAX` caracteres.
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from coach.domain.vocab import BodyRegion
from coach.wellness.models import CheckIn, Closing, Pain, SessionWellness, Side

#: Teto da nota da dor no texto: cortada, sai com NOTE_MAX caracteres.
NOTE_MAX = 100

#: Nome de cada região no texto (RF-07: a região da dor vem da lista do perfil).
_REGION_LABELS: dict[BodyRegion, str] = {
    BodyRegion.NECK: "pescoço",
    BodyRegion.SHOULDER: "ombro",
    BodyRegion.ELBOW: "cotovelo",
    BodyRegion.WRIST_HAND: "punho ou mão",
    BodyRegion.THORACIC_SPINE: "coluna torácica",
    BodyRegion.LOWER_BACK: "coluna lombar",
    BodyRegion.HIP: "quadril",
    BodyRegion.KNEE: "joelho",
    BodyRegion.ANKLE_FOOT: "tornozelo ou pé",
}

#: Lado no texto: «ambos», gravado pelo app, sai como «os dois lados».
_SIDE_LABELS: dict[Side, str] = {
    Side.LEFT: "esquerdo",
    Side.RIGHT: "direito",
    Side.BOTH: "os dois lados",
}

#: Regiões do meio do corpo: pescoço e as duas colunas saem sem lado.
_NO_SIDE_REGIONS = frozenset(
    {BodyRegion.NECK, BodyRegion.THORACIC_SPINE, BodyRegion.LOWER_BACK}
)


def wellness_lines(wellness: Mapping[UUID, SessionWellness]) -> list[str]:
    """O texto de cada treino: uma linha de check-in e uma de fechamento,
    só quando algo foi respondido naquele momento."""
    lines: list[str] = []
    for session in wellness.values():
        if session.check_in is not None:
            parts = _check_in_parts(session.check_in)
            if parts:
                lines.append(f"Check-in: {', '.join(parts)}")
        if session.closing is not None:
            parts = _closing_parts(session.closing)
            if parts:
                lines.append(f"Fechamento: {', '.join(parts)}")
    return lines


def _check_in_parts(check_in: CheckIn) -> list[str]:
    parts: list[str] = []
    if check_in.sleep is not None:
        parts.append(f"sono {check_in.sleep}/5")
    if check_in.energy is not None:
        parts.append(f"energia {check_in.energy}/5")
    parts.extend(_pain_parts(check_in.pains))
    return parts


def _closing_parts(closing: Closing) -> list[str]:
    parts: list[str] = []
    if closing.effort is not None:
        parts.append(f"esforço {closing.effort}/10")
    parts.extend(_pain_parts(closing.pains))
    return parts


def _pain_parts(pains: tuple[Pain, ...]) -> list[str]:
    """As dores no texto: uma dor zero sem região é «sem dor» (SPEC-005)."""
    if len(pains) == 1 and pains[0].intensity == 0 and pains[0].region is None:
        return ["sem dor"]
    return [f"dor {pain.intensity}/10{_where(pain)}" for pain in pains]


def _where(pain: Pain) -> str:
    """A dor com região (e lado, quando a região tem); com nota, a nota."""
    if pain.region is None:
        return ""
    label = _REGION_LABELS[pain.region]
    side = ""
    if pain.region not in _NO_SIDE_REGIONS and pain.side is not None:
        side = f", {_SIDE_LABELS[pain.side]}"
    note = f": «{pain.note[:NOTE_MAX]}»" if pain.note else ""
    return f" ({label}{side}{note})"
