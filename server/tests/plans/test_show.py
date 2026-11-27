"""``coach plano mostrar`` (T-026): o plano vira Markdown em linguagem simples.

O golden é o plano de exemplo do domínio renderizado com o catálogo mini; o
mesmo texto alimenta a F4 nos cartões de aprovação do app.
"""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from coach.catalog import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.violations import Violation
from coach.plans import render_markdown
from coach.plans.show import warnings_section
from tests.plans.conftest import BASE_PROFILE, FakePlanStore

try:
    from coach.plans import show_version
except ImportError:  # a costura chega no commit feat: vermelho por asserção (molde do T-082)
    show_version = None  # type: ignore[assignment]

GOLDEN = Path(__file__).resolve().parent / "golden_show.md"

_USED_EXERCISES = {
    e.exercise_id for d in example_plan().days for e in d.exercises
}

# Índices do exemplo (coach/domain/examples/valid_3x_full_body.json), para mutar
# o plano guardado como se tivesse saído de regras ou catálogo mais antigos.
_MONDAY = 0
_SQUAT = 2  # agachamento livre com barra: barra, anilhas e rack (básico do Treino A)
_HIP_MOBILITY = 1  # mobilidade de quadril 90/90: unilateral, 5–6 repetições (T-131)
_BENCH_PRESS_BARBELL = "3717d144-7815-4a97-9a56-956fb889c996"  # supino reto com barra


def _appears_as_exercise(name: str, markdown: str) -> bool:
    """O nome ocupa a coluna «Exercício» de uma linha da tabela, não um pedaço
    de outro nome (T-052: «Dead bug» é alternativa; «Dead bug alternado» é
    exercício do plano, e substring dava falso positivo)."""
    pattern = rf"^\| {re.escape(name)}(?: · superset [A-Z])? \|"
    return re.search(pattern, markdown, re.MULTILINE) is not None


def test_show_renders_the_example_plan_as_markdown(catalog: Catalog) -> None:
    assert render_markdown(example_plan(), catalog) == GOLDEN.read_text(encoding="utf-8")


def test_golden_names_come_from_the_catalog_not_from_a_stale_copy(catalog: Catalog) -> None:
    """O golden não apodrece: nomes usados aparecem, nomes fora do plano não."""
    golden = GOLDEN.read_text(encoding="utf-8")
    for entry in catalog.entries:
        assert _appears_as_exercise(entry.name, golden) == (entry.uuid in _USED_EXERCISES)


def _plan_changing(mutate: Callable[[dict[str, Any]], None]) -> MesocyclePlan:
    """O exemplo com uma mutação, como plano guardado antes de a regra mudar."""
    data = json.loads(example_plan().model_dump_json())
    mutate(data)
    return MesocyclePlan.model_validate(data)


def _shown(
    store: FakePlanStore,
    catalog: Catalog,
    plan: MesocyclePlan,
    profile_data: dict[str, Any] | None,
) -> str:
    """A saída de ``coach plano mostrar`` da versão semeada com o perfil dado.

    ``profile_data`` é o snapshot do perfil guardado; ``None`` deixa a versão
    sem perfil legível (o ``athlete_profile_id`` não aponta linha nenhuma).
    """
    assert show_version is not None, "coach.plans.show_version falta (commit feat)"
    profile_id = (
        store.save_profile("hash-de-teste", profile_data) if profile_data is not None else uuid4()
    )
    version_id = store.create_version(
        status="proposto",
        plan=plan,
        justification=plan.rationale,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v1",
        attempts=1,
        reason=None,
        athlete_profile_id=profile_id,
    )
    return show_version(store.get_version(version_id), catalog, store=store)


def test_show_lists_warnings_from_revalidation(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-087: sessão dentro da folga de duração vira a seção «Avisos» na hora.

    O perfil guardado da versão pede 57 min; o Treino A do exemplo (≈59 min) passa do
    teto e fica na folga: o «mostrar» revalida com o perfil guardado e mostra.
    """
    out = _shown(store, catalog, example_plan(), {**BASE_PROFILE, "minutos_por_sessao": 57})

    assert "## Avisos" in out
    assert "sessão do Treino A" in out
    assert "days[" not in out


def test_show_warning_line_names_day_and_exercise(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-087: aviso com caminho de exercício cita o dia em PT-BR e o nome, sem «days[»."""

    def wrong_pattern_alternative(data: dict[str, Any]) -> None:
        # alternativa de outro padrão: o conserto de hoje a retira, com aviso
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = [_BENCH_PRESS_BARBELL]

    out = _shown(store, catalog, _plan_changing(wrong_pattern_alternative), BASE_PROFILE)

    assert "## Avisos" in out
    assert "Treino A, Agachamento livre com barra" in out
    assert "days[" not in out


def test_show_plan_that_fails_today_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-087: plano que hoje seria reprovado é mostrado, com o alerta e as violações."""

    def rir_outside_the_rule(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["target_rir"] = 5

    out = _shown(store, catalog, _plan_changing(rir_outside_the_rule), BASE_PROFILE)

    assert "# Mesociclo — 6 voltas" in out
    assert "não passaria na validação de hoje" in out
    assert "básico com RIR 5" in out


def test_show_without_stored_profile_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-087: versão sem perfil guardado legível mostra o plano e avisa; não falha."""
    out = _shown(store, catalog, example_plan(), None)

    assert "# Mesociclo — 6 voltas" in out
    assert "## Avisos" in out
    assert "não pôde ser lido" in out


def test_show_without_warnings_matches_golden(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-087: versão sem avisos continua igual ao golden, sem a seção «Avisos».

    T-171: com o perfil guardado, a abertura ganha a estimativa de calendário: 6 voltas de 3
    treinos a 3 por semana são 18 treinos, cerca de 6 semanas.
    """
    out = _shown(store, catalog, example_plan(), BASE_PROFILE)

    estimate = (
        "No ritmo de 3 treinos por semana, as 6 voltas levam cerca de 6 semanas de calendário. "
        "É só uma estimativa: o dia do treino é o dia em que você treinar."
    )
    golden = GOLDEN.read_text(encoding="utf-8")
    assert out == golden.replace("uma volta nova.\n\n", f"uma volta nova.\n\n{estimate}\n\n", 1)


# Índices do exemplo para o dia e o exercício usados nas mutações do T-090.
_FRIDAY = 2
_LUNGE = 4  # afundo reverso com halteres, no bloco unilateral do Treino C


def test_show_plan_with_exercise_missing_from_catalog_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-090: exercício do plano guardado que saiu do catálogo não derruba o mostrar.

    Um plano antigo continua legível depois de uma limpeza do catálogo: a linha
    da tabela e a da recalibração mostram ``<uuid> (fora do catálogo)`` no lugar
    do nome, e o resto do plano sai normal.
    """
    removido = uuid4()

    def exercise_removed_from_catalog(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["exercise_id"] = str(removido)

    out = _shown(store, catalog, _plan_changing(exercise_removed_from_catalog), BASE_PROFILE)

    assert "# Mesociclo — 6 voltas" in out
    # T-092: a linha ganhou as colunas «Entra na» e «Se estiver ocupado».
    assert (
        f"| {removido} (fora do catálogo) | 3 | 4–6 repetições | 2 | 150 s | curta | "
        "Agachamento taça com halter | — |" in out
    )
    assert f"- {removido} (fora do catálogo): 2 séries (em vez de 3)" in out
    assert _appears_as_exercise("Supino reto com halteres", out)
    assert "days[" not in out


def test_show_plan_with_alternative_missing_from_catalog_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-090: alternativa que saiu do catálogo não derruba o mostrar.

    O plano sai inteiro; o conserto de hoje retira a alternativa e o aviso cita
    a UUID no lugar do nome.
    """
    removida = uuid4()

    def alternative_removed_from_catalog(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = [str(removida)]

    out = _shown(store, catalog, _plan_changing(alternative_removed_from_catalog), BASE_PROFILE)

    assert "# Mesociclo — 6 voltas" in out
    assert "## Avisos" in out
    assert str(removida) in out
    assert "days[" not in out


def test_show_with_unreadable_stored_profile_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-090: perfil guardado que não valida mais mostra o plano e avisa; não falha."""
    ilegivel = {**BASE_PROFILE, "experiencia": "mestre"}  # valor que o modelo não conhece

    out = _shown(store, catalog, example_plan(), ilegivel)

    assert "# Mesociclo — 6 voltas" in out
    assert "## Avisos" in out
    assert "não pôde ser lido" in out


def test_show_with_incomplete_stored_profile_still_renders(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-090: perfil guardado incompleto mostra o plano e avisa; não falha."""
    incompleto = {k: v for k, v in BASE_PROFILE.items() if k != "incremento_anilha_kg"}

    out = _shown(store, catalog, example_plan(), incompleto)

    assert "# Mesociclo — 6 voltas" in out
    assert "## Avisos" in out
    assert "não pôde ser lido" in out


def test_show_warning_for_whole_plan_has_only_the_message(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-090: aviso do plano inteiro sai só com a mensagem, sem lugar no fim.

    O aviso de joelho × quadril não aponta dia nenhum (caminho vazio): a linha
    não ganha «(dia)» nem «(dia, exercício)», ao contrário do aviso de sessão.
    """

    def knee_heavier_than_hip(data: dict[str, Any]) -> None:
        data["days"][_FRIDAY]["exercises"][_LUNGE]["sets"] = 5  # afundo: 3 → 5 séries

    out = _shown(store, catalog, _plan_changing(knee_heavier_than_hip), BASE_PROFILE)

    linha_inteira = next(
        linha for linha in out.splitlines() if linha.startswith("- aviso: séries por semana")
    )
    assert not re.search(
        r"\(Treino [A-G](?:, .+)?\)$",
        linha_inteira,
    )
    # contraste: aviso com caminho de dia ganha o lugar, provando que a régua distingue
    # (com 5 séries o afundo põe a versão média do Treino C na folga do teto de 40 min)
    assert re.search(r"^- aviso: a versão media do Treino C .*\(Treino C\)$", out, re.MULTILINE)


def test_show_warning_with_index_outside_the_plan_does_not_fail(catalog: Catalog) -> None:
    """T-090: aviso com índice fora do plano não derruba e não vaza «days[» na saída.

    A revalidação não produz caminho assim (valida o próprio plano que mostra),
    então o guarda mora na costura de renderização de avisos que o «gerar» usa
    (`warnings_section`), onde o contrato é implementado: dia fora do plano sai
    sem lugar; exercício fora do dia degrada para o dia, sem nome.
    """
    dia_fora = Violation(
        code="aviso.indice_fora_do_plano",
        path="days[9]",
        message="aviso do dia que não existe no plano",
    )
    exercicio_fora = Violation(
        code="aviso.indice_fora_do_plano",
        path="days[0].exercises[99]",
        message="aviso do exercício que não existe no dia",
    )

    out = warnings_section([dia_fora, exercicio_fora], example_plan(), catalog)

    assert out == (
        "## Avisos\n\n"
        "- aviso do dia que não existe no plano\n"
        "- aviso do exercício que não existe no dia (Treino A)"
    )
    assert "days[" not in out


# --- T-092: as três versões e as alternativas na saída (RF-17, RF-18) --------


def _versions_line_of(out: str) -> str:
    """A primeira linha «Versões: …» da saída (a da segunda do exemplo)."""
    return next((line for line in out.splitlines() if line.startswith("Versões:")), "")


def test_show_table_has_the_version_column(catalog: Catalog) -> None:
    """T-092: toda linha de exercício traz a coluna «Entra na» com a versão (RF-17)."""
    out = render_markdown(example_plan(), catalog)

    # um exercício de cada versão do exemplo sai com a palavra certa
    assert re.search(r"^\| Agachamento livre com barra \|.*\| curta \|", out, re.MULTILINE)
    assert re.search(r"^\| Supino reto com halteres \|.*\| média \|", out, re.MULTILINE)
    assert re.search(r"^\| Pallof press com elástico \|.*\| completa \|", out, re.MULTILINE)
    # e nenhuma linha de exercício fica sem ela
    rows = [
        line
        for line in out.splitlines()
        if line.startswith("| ") and not line.startswith("| Exercício ") and " --- " not in line
    ]
    assert rows
    for row in rows:
        assert re.search(r"\| (curta|média|completa) \|", row), row


def test_show_table_lists_alternatives_by_name(catalog: Catalog) -> None:
    """T-092: as alternativas saem por nome do catálogo, por «; », na ordem (RF-18)."""
    out = render_markdown(example_plan(), catalog)

    line = next(
        line for line in out.splitlines() if line.startswith("| Supino reto com halteres |")
    )
    assert "Supino reto com barra; Supino no chão com halteres" in line


def test_show_exercise_without_alternatives_shows_dash(catalog: Catalog) -> None:
    """T-092: exercício sem alternativa traz «—» na coluna «Se estiver ocupado»."""

    def without_alternatives(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = []

    out = render_markdown(_plan_changing(without_alternatives), catalog)

    assert re.search(
        r"^\| Agachamento livre com barra \|.*\| curta \| — \| — \|$", out, re.MULTILINE
    )


def test_show_alternative_missing_from_catalog_shows_uuid_mark(catalog: Catalog) -> None:
    """T-092: alternativa fora do catálogo sai como o exercício principal (T-090)."""
    gone = uuid4()

    def alternative_missing_from_catalog(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = [str(gone)]

    out = render_markdown(_plan_changing(alternative_missing_from_catalog), catalog)

    line = next(
        line
        for line in out.splitlines()
        if line.startswith("| Agachamento livre com barra |")
    )
    assert f"{gone} (fora do catálogo)" in line


def test_show_day_has_the_three_version_durations(catalog: Catalog) -> None:
    """T-092: cada dia abre com a duração das três versões, pela conta do validador (RF-17).

    T-173: os literais são a conta à mão do Treino A, com as constantes medidas — preparo de
    2 exercícios a 280 s = 560 s; agachamento 3 × (24 + 150 + 60) + 60 = 762 s, que dá a
    curta, 1.322 s = 22,03… min, «22,1»; a média soma o supino, 3 × (24 + 120 + 60) + 60 =
    672 s: 1.994 s = 33,23… min, «33,3»; a completa soma o terra unilateral (660 s), o Pallof
    press (570 s) e a prancha (320 s): 3.544 s = 59,0666… min, «59,1».
    """
    out = render_markdown(example_plan(), catalog)

    # a linha vem logo depois do título do dia, antes do primeiro bloco
    after_title = out.split("### Treino A\n\n", 1)[1].splitlines()[0]
    assert re.fullmatch(
        r"Versões: curta \d+,\d min · média \d+,\d min · completa \d+,\d min", after_title
    )
    assert after_title == "Versões: curta 22,1 min · média 33,3 min · completa 59,1 min"


def test_show_uses_the_stored_profile_limits_for_durations(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-092: os limites do perfil guardado da versão alimentam a linha das versões.

    T-173: com preparo de 300 s por exercício (600 s nos 2 do Treino A), a curta dá 600 s +
    762 s = 1.362 s = 22,7 min; a média, 600 s + 1.434 s = 2.034 s = 33,9 min; a completa,
    600 s + 2.984 s = 3.584 s = 59,7333… min, para cima «59,8».
    """
    profile_data = {**BASE_PROFILE, "plan_limits": {"prep_seconds_per_exercise": 300}}

    out = _shown(store, catalog, example_plan(), profile_data)

    assert _versions_line_of(out) == "Versões: curta 22,7 min · média 33,9 min · completa 59,8 min"


def test_show_has_the_versions_legend(catalog: Catalog) -> None:
    """T-092: a abertura das semanas de progressão explica as versões e a coluna da troca."""
    out = render_markdown(example_plan(), catalog)

    opening = out.split("### ", 1)[0]
    legend = next(
        (
            line
            for line in opening.splitlines()
            if "curta" in line and "média" in line and "completa" in line
        ),
        "",
    )
    assert "Se estiver ocupado" in legend
    assert "mesmas séries" in legend
    assert "mesma faixa" in legend


# --- T-093: a linha das versões arredonda como o aviso ------------------------


def test_show_versions_line_rounds_up(catalog: Catalog) -> None:
    """T-093: a linha arredonda para cima na primeira casa, igual ao aviso de duração.

    A completa do Treino C do exemplo dá 560 s de preparo + 894 s do superset (3 × (24 + 60)
    + 60 duas vezes, mais 3 descansos de 90 s) + 660 s + 570 s + 432 s = 3.116 s =
    51,9333… min: a segunda casa é 3, então o arredondamento ao mais próximo diria «51,9»;
    para cima é «52,0» — o número que o aviso da mesma sessão mostra.
    """
    out = render_markdown(example_plan(), catalog)

    treino_c = out.split("### Treino C\n\n", 1)[1].splitlines()[0]
    assert treino_c == "Versões: curta 24,3 min · média 35,3 min · completa 52,0 min"


def test_show_versions_line_matches_the_duration_warning(
    store: FakePlanStore, catalog: Catalog
) -> None:
    """T-093: o «completa» da linha do dia é o número do aviso de duração dele.

    Com teto de 51 min, a completa do Treino C (51,9333… min) cai na folga: o aviso
    arredonda para cima («52,0») e a linha das versões daquele dia mostra o mesmo número,
    não o «51,9» do arredondamento ao mais próximo. Os Treinos A e B do exemplo passam da
    folga de 5% com esse teto, então o plano encolhe o Pallof press do A para 1 série e a
    prancha com remada do B para 2: os três treinos ficam na folga e o aviso do C aparece.
    """

    def shorten_a_and_b(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][5]["sets"] = 1  # Pallof press do Treino A
        data["days"][1]["exercises"][4]["sets"] = 2  # prancha com remada de kettlebell do Treino B

    out = _shown(
        store,
        catalog,
        _plan_changing(shorten_a_and_b),
        {**BASE_PROFILE, "minutos_por_sessao": 51},
    )

    treino_c = out.split("### Treino C\n\n", 1)[1].splitlines()[0]
    na_linha = re.search(r"completa (\d+,\d) min", treino_c)
    assert na_linha is not None, treino_c
    aviso = next(line for line in out.splitlines() if "a sessão do Treino C" in line)
    no_aviso = re.search(r"duração estimada de (\d+,\d) min", aviso)
    assert no_aviso is not None, aviso
    assert na_linha.group(1) == no_aviso.group(1) == "52,0"


# --- T-093: as células da tabela escapam «|» e quebra de linha ----------------

_SQUAT_UUID = "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"  # agachamento livre com barra


def _catalog_renaming(catalog: Catalog, exercise_uuid: str, name: str) -> Catalog:
    """O catálogo com um exercício renomeado, para um nome que o Markdown odeia."""
    return Catalog(
        [
            entry.model_copy(update={"name": name}) if str(entry.uuid) == exercise_uuid else entry
            for entry in catalog.entries
        ]
    )


def _cells(row: str) -> list[str]:
    """As células da linha de tabela, separadas só pelas barras não escapadas."""
    return re.split(r"(?<!\\)\|", row)[1:-1]


def test_show_escapes_pipe_in_note(catalog: Catalog) -> None:
    """T-093: «|» na observação sai escapada e a linha segue com oito células."""

    def note_with_pipe(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["notes"] = "Manter | barra presa"

    out = render_markdown(_plan_changing(note_with_pipe), catalog)

    row = next((line for line in out.splitlines() if line.startswith("| Agachamento")), "")
    assert "Manter \\| barra presa" in row
    assert len(_cells(row)) == 8


def test_show_escapes_pipe_in_exercise_name(catalog: Catalog) -> None:
    """T-093: «|» no nome do exercício sai escapada na célula «Exercício»."""
    pipe_catalog = _catalog_renaming(catalog, _SQUAT_UUID, "Agachamento | livre com barra")

    out = render_markdown(example_plan(), pipe_catalog)

    row = next((line for line in out.splitlines() if line.startswith("| Agachamento")), "")
    assert row.startswith("| Agachamento \\| livre com barra |")
    assert len(_cells(row)) == 8


def test_show_escapes_pipe_in_alternative_name(catalog: Catalog) -> None:
    """T-093: «|» no nome de uma alternativa sai escapada em «Se estiver ocupado»."""
    pipe_catalog = _catalog_renaming(catalog, _BENCH_PRESS_BARBELL, "Supino | reto com barra")

    def barbell_as_alternative(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = [_BENCH_PRESS_BARBELL]

    out = render_markdown(_plan_changing(barbell_as_alternative), pipe_catalog)

    row = next((line for line in out.splitlines() if line.startswith("| Agachamento")), "")
    assert "Supino \\| reto com barra" in row
    assert len(_cells(row)) == 8


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_show_line_break_in_note_becomes_space(catalog: Catalog, line_break: str) -> None:
    """T-093: quebra de linha na observação sai um espaço, sem partir a linha da tabela."""

    def note_with_line_break(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["notes"] = (
            f"Desça lento.{line_break}Suba controlado."
        )

    out = render_markdown(_plan_changing(note_with_line_break), catalog)

    row = next((line for line in out.splitlines() if line.startswith("| Agachamento")), "")
    assert "Desça lento. Suba controlado." in row
    assert len(_cells(row)) == 8


def test_show_every_table_row_has_eight_cells(catalog: Catalog) -> None:
    """T-093: com «|» no nome, na alternativa e na observação, toda linha da tabela
    segue com exatamente oito células separadas pelas barras não escapadas."""
    com_barras = _catalog_renaming(catalog, _SQUAT_UUID, "Agachamento | livre com barra")
    com_barras = _catalog_renaming(com_barras, _BENCH_PRESS_BARBELL, "Supino | reto com barra")

    def pipes_everywhere(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT]["alternatives"] = [_BENCH_PRESS_BARBELL]
        data["days"][_MONDAY]["exercises"][_SQUAT]["notes"] = "Barra | presa no rack"

    out = render_markdown(_plan_changing(pipes_everywhere), com_barras)

    rows = [line for line in out.splitlines() if line.startswith("|")]
    assert rows
    for row in rows:
        assert len(_cells(row)) == 8, row


# --- Texto da célula «Faixa» (T-131: o lado por extenso, sem convenção) ---------


def _range_cell(out: str, name: str) -> str:
    """A célula «Faixa» da linha do exercício dado."""
    row = next(line for line in out.splitlines() if line.startswith(f"| {name}"))
    return row.split("|")[3].strip()


def _catalog_marking_alternating(catalog: Catalog, name: str) -> Catalog:
    """O mesmo catálogo com a marca de alternado na entrada dada."""
    entries = [
        entry
        if entry.name != name
        else CatalogEntry.model_validate(entry.model_dump() | {"alternating": True})
        for entry in catalog
    ]
    return Catalog(entries)


def test_show_range_of_bilateral_exercise_has_no_side_note(catalog: Catalog) -> None:
    """T-131: bilateral continua sem nota de lado na célula da faixa."""

    def squat_8_to_10(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_SQUAT] |= {"range_min": 8, "range_max": 10}

    out = render_markdown(_plan_changing(squat_8_to_10), catalog)

    assert _range_cell(out, "Agachamento livre com barra") == "8–10 repetições"


def test_show_range_of_unilateral_exercise_says_each_side(catalog: Catalog) -> None:
    """T-131: unilateral sem a marca diz «com cada lado», não «por lado»."""
    out = render_markdown(example_plan(), catalog)

    assert _range_cell(out, "Mobilidade de quadril 90/90") == "5–6 repetições com cada lado"


def test_show_range_of_alternating_exercise_says_to_switch_sides(
    catalog: Catalog,
) -> None:
    """T-131: a marca de alternado escreve a troca de lado por extenso."""
    alternado = _catalog_marking_alternating(catalog, "Mobilidade de quadril 90/90")

    out = render_markdown(example_plan(), alternado)

    assert (
        _range_cell(out, "Mobilidade de quadril 90/90")
        == "5–6 repetições com cada lado, trocando de lado a cada repetição"
    )


def test_show_range_of_unilateral_seconds_says_each_side(catalog: Catalog) -> None:
    """T-131: unilateral em segundos também diz «com cada lado»."""
    out = render_markdown(example_plan(), catalog)

    assert _range_cell(out, "Equilíbrio unipodal") == "20–30 segundos com cada lado"


def test_show_range_of_exercise_out_of_catalog_is_not_alternating(
    catalog: Catalog,
) -> None:
    """T-131: fora do catálogo não há marca; vale o unilateral simples."""
    removido = uuid4()

    def hip_mobility_out_of_catalog(data: dict[str, Any]) -> None:
        data["days"][_MONDAY]["exercises"][_HIP_MOBILITY]["exercise_id"] = str(removido)

    out = render_markdown(_plan_changing(hip_mobility_out_of_catalog), catalog)

    assert (
        _range_cell(out, f"{removido} (fora do catálogo)") == "5–6 repetições com cada lado"
    )
