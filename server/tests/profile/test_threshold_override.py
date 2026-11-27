"""Sobrescritas de limites no perfil: parciais, mudam só o campo dado (RF-14; SPEC-001 § Regras)."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.profile.model import AthleteProfile


def test_sobrescrita_parcial_de_limites_muda_so_o_campo(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict(plan_limits={"strength_sets_max": 4}))
    assert perfil.plan_limits is not None
    mudado = perfil.plan_limits
    padrao = PlanLimits()
    assert mudado.strength_sets_max == 4
    assert mudado.strength_sets_min == padrao.strength_sets_min
    assert mudado.model_dump(exclude={"strength_sets_max"}) == padrao.model_dump(
        exclude={"strength_sets_max"}
    )


def test_sobrescrita_parcial_de_equilibrio_muda_so_o_campo(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    perfil = AthleteProfile.model_validate(
        perfil_dict(balance_thresholds={"max_knee_hip_imbalance": 0.1})
    )
    assert perfil.balance_thresholds is not None
    mudado = perfil.balance_thresholds
    padrao = BalanceThresholds()
    assert mudado.max_knee_hip_imbalance == pytest.approx(0.1)
    assert mudado.model_dump(exclude={"max_knee_hip_imbalance"}) == padrao.model_dump(
        exclude={"max_knee_hip_imbalance"}
    )


def test_sem_sobrescrita_os_limites_ficam_fora(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict())
    assert perfil.balance_thresholds is None
    assert perfil.plan_limits is None


def test_campo_desconhecido_na_sobrescrita_e_recusado(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    with pytest.raises(ValidationError):
        AthleteProfile.model_validate(perfil_dict(plan_limits={"series_por_semana": 9}))


def test_sobrescrita_fora_do_intervalo_e_recusada(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    with pytest.raises(ValidationError):
        AthleteProfile.model_validate(perfil_dict(balance_thresholds={"min_pull_to_push_ratio": 0}))
