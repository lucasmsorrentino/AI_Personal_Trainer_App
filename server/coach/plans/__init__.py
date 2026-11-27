"""Caso de uso do plano de treino (T-026): gerar, mostrar, aprovar e rejeitar.

A CLI liga estes casos de uso aos comandos ``coach plano …`` no container (P-09,
opção a); a F4 reaproveita os mesmos casos de uso nos cartões de aprovação do
app.
"""

from coach.plans.approve import ApprovalFailed, ApproveResult, PlanError, approve_plan
from coach.plans.generate import GenerateResult, generate_plan
from coach.plans.reject import reject_plan
from coach.plans.show import render_markdown, show_version
from coach.plans.store import (
    PlanStore,
    PlanVersionInfo,
    SqlPlanStore,
    VersionNotFound,
)

__all__ = [
    "ApprovalFailed",
    "ApproveResult",
    "GenerateResult",
    "PlanError",
    "PlanStore",
    "PlanVersionInfo",
    "SqlPlanStore",
    "VersionNotFound",
    "approve_plan",
    "generate_plan",
    "reject_plan",
    "render_markdown",
    "show_version",
]
