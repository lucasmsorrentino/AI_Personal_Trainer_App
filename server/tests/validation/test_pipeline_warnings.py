"""O plano com só avisos sai aprovado pelo pipeline (T-089).

``validate_with_warnings`` é a porta completa do validador: quando a única violação é um
aviso ``aviso.*`` — aqui, uma sessão dentro da folga de duração (R16) —, o plano volta
aprovado (``plan`` preenchido, ``violations`` vazia) e o aviso fica consultável em
``warnings``. O prefixo ``aviso.`` é o que garante isso hoje; o teste prende o comportamento
de ponta a ponta, pelas quatro camadas.
"""

import json
from pathlib import Path

from coach.catalog.loader import load_catalog
from coach.domain.plan import example_plan
from coach.domain.vocab import Equipment
from coach.validation.pipeline import ValidationContext, validate_with_warnings

CATALOG_MINI = Path(__file__).resolve().parents[1] / "fixtures" / "catalog_mini.yaml"


def test_pipeline_approves_plan_with_only_tolerance_warnings() -> None:
    # guarda: Treino A a 59,1 min com teto de 58 — dentro da folga de 5% (60,9) — sai
    # aprovado, com o aviso consultável; tratar aviso como reprovação derruba o teste
    text = json.dumps(example_plan().model_dump(mode="json"), ensure_ascii=False)
    ctx = ValidationContext(
        catalog=load_catalog(CATALOG_MINI),
        session_minutes=58,
        equipment=frozenset(Equipment),
    )
    outcome = validate_with_warnings(text, ctx)
    assert outcome.plan is not None
    assert outcome.violations == []
    assert "aviso.duracao" in [v.code for v in outcome.warnings]
