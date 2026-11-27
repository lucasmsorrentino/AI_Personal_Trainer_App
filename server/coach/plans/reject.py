"""``coach plano rejeitar`` (T-026): a proposta recusada, com o motivo.

Só versão ``proposto`` é rejeitada; o motivo gravado em ``plan_version.reason``
documenta a decisão e alimenta o replanejamento da F4.
"""

from uuid import UUID

from coach.plans.approve import PlanError
from coach.plans.store import PlanStore, VersionNotFound


def reject_plan(version_id: UUID, reason: str, *, store: PlanStore) -> None:
    """Rejeita a versão proposta, gravando o motivo."""
    if not reason.strip():
        raise PlanError("Diga o motivo da rejeição em --motivo; ele fica no histórico.")
    with store.lock():
        try:
            version = store.get_version(version_id)
        except VersionNotFound as error:
            raise PlanError(
                f"A versão {version_id} não existe; veja o id impresso por «coach plano gerar»."
            ) from error
        if version.status != "proposto":
            raise PlanError(
                f"A versão {version_id} está «{version.status}»; só versão «proposto» "
                "é rejeitada."
            )
        store.reject(version_id, reason.strip())
