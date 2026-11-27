"""``to_llm_text`` (T-071): o texto compacto que a IA lê.

Teto de 12 mil caracteres com agregação das voltas mais antigas (o balanço
por exercício nunca é cortado), a frase única sem histórico e a privacidade:
o feedback da sessão vai, com rótulo e teto próprios (T-094); ids, não. A
volta é a unidade (T-170): o texto diz «volta», a volta em andamento vem
«em andamento» e os dias de calendário são só informação.
"""

from __future__ import annotations

from datetime import date, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from coach.catalog import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.vocab import (
    BodyRegion,
    Equipment,
    Laterality,
    Level,
    MovementPattern,
    ProgressionMethod,
    Unit,
    Weekday,
    WorkoutVersion,
)
from coach.mapping.notes import EntrySide
from coach.progress import ActivePlanVersion, build_progress, to_llm_text
from coach.progress.alternatives import (
    entry_exercise_map,
    reattribute_alternative_logs,
)
from coach.progress.sides import SideEntry, entry_sides, pair_side_logs
from coach.progress.text import LLM_TEXT_MAX, NO_HISTORY_TEXT
from coach.wellness.models import (
    CheckIn,
    Closing,
    Moment,
    Pain,
    SessionWellness,
    Side,
)
from tests.progress.conftest import (
    BENCH,
    BENCH_ID,
    DAY_QUA,
    DAY_SEG,
    DAY_SEX,
    DEADBUG_ID,
    PLANK,
    PLANK_ID,
    PULLUP,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    day,
    log,
    logs_for,
    plan,
    prescription,
    serie,
    session,
)

START = date(2026, 10, 26)  # segunda-feira


def _summary(catalog, sessions, logs, today, plan_obj=None, *, wellness=None, text_loads=None):
    if plan_obj is None:
        plan_obj = plan(
            day(Weekday.MONDAY, prescription(catalog, SQUAT)),
            day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
            day(Weekday.FRIDAY, prescription(catalog, PLANK, range_min=30, range_max=60)),
        )
    return build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        sessions,
        logs,
        catalog,
        today,
        wger_exercise_ids=WGER_IDS,
        day_plans={DAY_SEG: plan_obj.days[0], DAY_QUA: plan_obj.days[1], DAY_SEX: plan_obj.days[2]},
        wellness=wellness,
        text_loads=text_loads,
    )


def test_without_workouts_the_text_is_the_single_sentence(catalog) -> None:
    summary = _summary(catalog, [], [], date(2026, 11, 4))

    assert to_llm_text(summary) == NO_HISTORY_TEXT == "Sem histórico de treino neste plano."


def test_the_llm_text_carries_a_whole_mesocycle_under_the_ceiling(catalog) -> None:
    """6 semanas × 5 treinos cabem inteiros; o balanço vem completo."""
    sessions, logs = [], []
    day_ids = [DAY_SEG, DAY_QUA, DAY_SEX, DAY_SEG, DAY_QUA]
    for week in range(6):
        for offset, day_id in enumerate(day_ids):
            when = at(START + timedelta(days=7 * week + offset))
            treino = session(day_id, when)
            sessions.append(treino)
            logs.extend(logs_for(treino, 615, [{"reps": 10, "rir": 2, "weight": 60}] * 3))

    summary = _summary(catalog, sessions, logs, START + timedelta(days=41))
    text = to_llm_text(summary)

    assert len(text) <= LLM_TEXT_MAX
    # nenhuma linha de treino foi dobrada em agregado semanal
    for treino in sessions:
        assert treino.datetime_start.strftime("%d/%m") in text
    # o balanço por exercício vem inteiro
    assert catalog.get(SQUAT).name in text


def _big_text(
    days: int,
    per_day: int,
    weeks: int,
    sets_per_exercise: int = 3,
    note: str = "",
    sides_and_alternatives: bool = False,
    wellness: bool = False,
    text_load: str | None = None,
    last_week_done: int | None = None,
) -> tuple[str, list[CatalogEntry]]:
    """Um plano sintético no limite: ``days`` dias × ``per_day`` exercícios de
    nome de 80 caracteres (o limite do catálogo), ``weeks`` semanas com todos
    os treinos feitos, cada sessão com a anotação ``note``. Com
    ``last_week_done``, a última semana só tem os primeiros treinos — a última
    volta fica em andamento. Com
    ``sides_and_alternatives``, cada exercício vem com um par de entradas de
    lado e as séries feitas com um exercício trocado fora do catálogo — toda
    linha de balanço ganha as linhas de lados e de alternativa. Com
    ``wellness``, toda sessão traz o check-in (com dor anotada no teto da
    nota) e o fechamento. Com ``text_load``, o primeiro exercício ganha a
    frase de carga em texto. Devolve o texto da IA e as entradas do catálogo."""
    entries = [
        CatalogEntry(
            uuid=uuid5(NAMESPACE_URL, f"coach:testes:progresso:{i}"),
            name=f"Exercício sintético {i:02d} ".ljust(80, "x"),
            pattern=MovementPattern.KNEE_DOMINANT,
            laterality=Laterality.BILATERAL,
            unit=Unit.REPETITIONS,
            equipment=(Equipment.BARBELL,),
            level=Level.BEGINNER,
            loaded_regions=(BodyRegion.KNEE,),
            allowed_methods=(ProgressionMethod.DOUBLE_PROGRESSION,),
            suggested_method=ProgressionMethod.DOUBLE_PROGRESSION,
            can_be_main_lift=False,
        )
        for i in range(days * per_day)
    ]
    catalog = Catalog(entries)
    weekdays = (
        Weekday.MONDAY,
        Weekday.TUESDAY,
        Weekday.WEDNESDAY,
        Weekday.THURSDAY,
        Weekday.FRIDAY,
        Weekday.SATURDAY,
        Weekday.SUNDAY,
    )
    day_plans = [
        day(
            weekdays[d],
            *(prescription(catalog, entry.uuid) for entry in entries[d * per_day :][:per_day]),
        )
        for d in range(days)
    ]
    # o mesociclo valida progressão ≤ 6 semanas: as semanas longas vêm das
    # sessões e do today, como no teste das 40 semanas
    plan_obj = plan(*day_plans)
    day_ids = [19 + 2 * d for d in range(days)]
    ids_by_uuid = {entry.uuid: 1000 + i for i, entry in enumerate(entries)}
    sessions, logs = [], []
    wellness_by_session: dict[UUID, SessionWellness] = {}
    for week in range(weeks):
        week_days = days
        if last_week_done is not None and week == weeks - 1:
            week_days = last_week_done
        for d, day_id in enumerate(day_ids[:week_days]):
            treino = session(day_id, at(START + timedelta(days=7 * week + d)), notes=note)
            sessions.append(treino)
            if wellness:
                wellness_by_session[treino.id] = SessionWellness(
                    check_in=CheckIn(
                        sleep=3,
                        energy=4,
                        pains=(
                            Pain(
                                intensity=5,
                                region=BodyRegion.SHOULDER,
                                side=Side.RIGHT,
                                note="n" * 100,
                                moment=Moment.PRE,
                            ),
                        ),
                    ),
                    closing=Closing(effort=8, pains=(Pain(intensity=0, moment=Moment.POST),)),
                )
            for i, entry in enumerate(entries[d * per_day :][:per_day]):
                if not sides_and_alternatives:
                    same_set = [{"reps": 12, "rir": 2, "weight": 60}] * sets_per_exercise
                    logs.extend(logs_for(treino, ids_by_uuid[entry.uuid], same_set))
                    continue
                # entradas de lado (3000 + 2i, 3001 + 2i) e o exercício trocado
                # (9000 + i, fora do catálogo → «outro exercício»)
                swapped = 9000 + (d * per_day) + i
                for one_set in range(sets_per_exercise):
                    when = treino.datetime_start.replace(minute=one_set)
                    logs.append(
                        log(
                            treino.id,
                            swapped,
                            when=when,
                            reps=12,
                            rir=2,
                            weight=60,
                            slot_entry=3000 + 2 * ((d * per_day) + i),
                        )
                    )
                    logs.append(
                        log(
                            treino.id,
                            swapped,
                            when=treino.datetime_start.replace(minute=one_set + 10),
                            reps=12,
                            rir=2,
                            weight=60,
                            slot_entry=3001 + 2 * ((d * per_day) + i),
                        )
                    )
    side_balances, alternative_uses = [], []
    if sides_and_alternatives:
        entry_exercises: dict[int, int] = {}
        sides_map: dict[int, SideEntry] = {}
        for i, entry in enumerate(entries):
            wger_id = ids_by_uuid[entry.uuid]
            entry_exercises[3000 + 2 * i] = wger_id
            entry_exercises[3001 + 2 * i] = wger_id
            sides_map[3000 + 2 * i] = SideEntry(
                side=EntrySide.LEFT, slot=4000 + i, exercise=wger_id
            )
            sides_map[3001 + 2 * i] = SideEntry(
                side=EntrySide.RIGHT, slot=4000 + i, exercise=wger_id
            )
        logs, alternative_uses = reattribute_alternative_logs(logs, entry_exercises)
        logs, side_balances = pair_side_logs(logs, sides_map)
    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        sessions,
        logs,
        catalog,
        START + timedelta(days=7 * weeks - 1),
        wger_exercise_ids={local: uuid for uuid, local in ids_by_uuid.items()},
        day_plans={day_id: day_plans[d] for d, day_id in enumerate(day_ids)},
        side_balances=side_balances,
        alternative_uses=alternative_uses,
        wellness=wellness_by_session or None,
        text_loads={ids_by_uuid[entries[0].uuid]: text_load} if text_load else None,
    )
    return to_llm_text(summary), entries


def test_the_ceiling_holds_with_a_large_balance_and_full_length_names() -> None:
    """75 exercícios com nomes de 80 caracteres (o limite do catálogo), 5 dias
    × 15 exercícios e 6 semanas × 5 treinos: o texto cabe nos 12 mil e o
    balanço de cada exercício continua inteiro, com o nome completo."""
    text, entries = _big_text(days=5, per_day=15, weeks=6)

    assert len(text) <= LLM_TEXT_MAX
    for entry in entries:  # nenhum balanço foi cortado nem o nome, abreviado
        assert entry.name in text


def test_over_the_ceiling_the_oldest_weeks_fold_and_the_balance_survives(catalog) -> None:
    """40 semanas × 5 treinos: as semanas antigas viram agregado, o resto fica."""
    sessions, logs = [], []
    day_ids = [DAY_SEG, DAY_QUA, DAY_SEX, DAY_SEG, DAY_QUA]
    for week in range(40):
        for offset, day_id in enumerate(day_ids):
            when = at(START + timedelta(days=7 * week + offset))
            treino = session(day_id, when)
            sessions.append(treino)
            logs.extend(logs_for(treino, 615, [{"reps": 10, "rir": 2, "weight": 60}] * 3))

    summary = _summary(catalog, sessions, logs, START + timedelta(days=279))
    text = to_llm_text(summary)

    assert len(text) <= LLM_TEXT_MAX
    assert "Volta 1:" in text  # a volta mais antiga virou agregado
    # os treinos mais recentes continuam como linha própria
    for treino in sessions[-5:]:
        assert f"- {treino.datetime_start.strftime('%d/%m')} (" in text
    # o balanço por exercício nunca é cortado
    assert catalog.get(SQUAT).name in text


def test_the_text_carries_the_session_notes_but_no_ids(catalog) -> None:
    """A anotação da sessão vai, na linha do feedback; ids de sessão, rotina e
    log, não. Datas podem ir."""
    treino = session(DAY_SEG, at(START), notes="Sessao secreta do T-008")
    logs = [
        *logs_for(treino, 615, [{"reps": 10, "rir": 2, "weight": 60}]),
    ]

    summary = _summary(catalog, [treino], logs, START)
    text = to_llm_text(summary)

    assert "  Feedback do aluno: «Sessao secreta do T-008»" in text
    assert str(treino.id) not in text
    assert str(logs[0].id) not in text
    assert "rotina" not in text.lower()
    assert START.strftime("%d/%m") in text  # a data pode


# --- T-094: a anotação da sessão vai para a IA ------------------------------------


def _entry(i: int) -> CatalogEntry:
    """Exercício sintético curto, só para o formato da linha de feedback."""
    return CatalogEntry(
        uuid=uuid5(NAMESPACE_URL, f"coach:testes:feedback:{i}"),
        name=f"Exercício sintético {i:02d}",
        pattern=MovementPattern.KNEE_DOMINANT,
        laterality=Laterality.BILATERAL,
        unit=Unit.REPETITIONS,
        equipment=(Equipment.BARBELL,),
        level=Level.BEGINNER,
        loaded_regions=(BodyRegion.KNEE,),
        allowed_methods=(ProgressionMethod.DOUBLE_PROGRESSION,),
        suggested_method=ProgressionMethod.DOUBLE_PROGRESSION,
        can_be_main_lift=False,
    )


def test_the_text_shows_the_feedback_under_its_workout_line() -> None:
    """O exemplo do aceite: 9/10 exercícios em 16/11 com anotação — a linha do
    feedback vem logo abaixo da linha do treino, com dois espaços de recuo."""
    entries = [_entry(i) for i in range(10)]
    catalog = Catalog(entries)
    plan_obj = plan(
        day(Weekday.MONDAY, *(prescription(catalog, entry.uuid) for entry in entries)),
        day(Weekday.WEDNESDAY, prescription(catalog, entries[0].uuid)),
        day(Weekday.FRIDAY, prescription(catalog, entries[1].uuid)),
    )
    start = date(2026, 11, 16)  # segunda-feira
    treino = session(
        DAY_SEG,
        at(start),
        impression="2",
        notes="não achei o bosu, por isso não fiz o equilíbrio.",
    )
    ids_by_uuid = {entry.uuid: 2000 + i for i, entry in enumerate(entries)}
    logs = [
        log(
            treino.id,
            ids_by_uuid[entry.uuid],
            when=treino.datetime_start,
            reps=10,
            rir=2,
            weight=60,
        )
        for entry in entries[:9]
    ]
    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=start),
        [treino],
        logs,
        catalog,
        start,
        wger_exercise_ids={local: uuid for uuid, local in ids_by_uuid.items()},
        day_plans={
            DAY_SEG: plan_obj.days[0],
            DAY_QUA: plan_obj.days[1],
            DAY_SEX: plan_obj.days[2],
        },
    )

    text = to_llm_text(summary)

    assert (
        "- 16/11 (segunda): 9/10 exercícios, impressão 2\n"
        "  Feedback do aluno: «não achei o bosu, por isso não fiz o equilíbrio.»"
    ) in text


def test_without_notes_the_text_has_no_feedback_line(catalog) -> None:
    """Sem anotação, não há linha de feedback: um resumo em que nenhuma sessão
    tem anotação sai igual ao de antes, caractere por caractere."""
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, 615, [serie(10, 2, 60)])

    summary = _summary(catalog, [treino], logs, START)
    text = to_llm_text(summary)

    assert not [line for line in text.splitlines() if line.startswith("  Feedback do aluno:")]


def test_a_long_feedback_is_cut_at_the_note_cap(catalog) -> None:
    """Anotação de 1.500 letras sai com as 999 primeiras + «…»: 1.000
    caracteres entre as aspas."""
    treino = session(DAY_SEG, at(START), notes="a" * 1500)
    logs = logs_for(treino, 615, [serie(10, 2, 60)])

    summary = _summary(catalog, [treino], logs, START)
    text = to_llm_text(summary)

    assert f"  Feedback do aluno: «{'a' * 999}…»" in text
    assert "a" * 1000 not in text


def test_over_the_ceiling_the_oldest_feedback_goes_first(catalog) -> None:
    """Anotação longa em toda sessão, 6 semanas: o texto cabe no teto, traz o
    feedback da sessão mais nova, não traz o da mais antiga — a semana dobrada
    em agregado perde as linhas e, com elas, o feedback — e o balanço continua
    com uma linha para cada exercício do plano, contados pelo plano."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
        day(Weekday.FRIDAY, prescription(catalog, PLANK, range_min=30, range_max=60)),
    )
    sessions, logs = [], []
    day_ids = [DAY_SEG, DAY_QUA, DAY_SEX, DAY_SEG, DAY_QUA]
    for week in range(6):
        for i, day_id in enumerate(day_ids):
            when = at(START + timedelta(days=7 * week + i))
            note = f"feedback da semana {week + 1:02d} treino {i}" + "x" * 1100
            treino = session(day_id, when, notes=note)
            sessions.append(treino)
            logs.extend(logs_for(treino, 615, [serie(10, 2, 60)]))

    summary = _summary(catalog, sessions, logs, START + timedelta(days=41), plan_obj)
    text = to_llm_text(summary)

    assert len(text) <= LLM_TEXT_MAX
    assert "  Feedback do aluno: «feedback da semana 06 treino 4" in text
    assert "feedback da semana 01 treino 0" not in text
    # uma linha de balanço para cada exercício do plano, e só para eles:
    # os nomes esperados vêm do plano, não de uma lista fixa
    plan_names = {
        catalog.get(prescription.exercise_id).name
        for day_plan in plan_obj.days
        for prescription in day_plan.exercises
    }
    balance_section = text.split("Balanço por exercício:\n", 1)[1]
    balance_names = [
        line[2:].partition(":")[0]
        for line in balance_section.splitlines()
        if line.startswith("- ")
    ]
    assert len(balance_names) == len(plan_names)
    assert set(balance_names) == plan_names


def test_the_ceiling_holds_with_a_note_in_every_session() -> None:
    """O pior caso: toda sessão com anotação de 1.000 caracteres, 52 semanas —
    o texto nunca passa de LLM_TEXT_MAX."""
    text, _ = _big_text(days=7, per_day=15, weeks=52, sets_per_exercise=1, note="b" * 1000)

    assert len(text) <= LLM_TEXT_MAX


# --- T-076: teto garantido e plurais --------------------------------------------


def test_text_never_exceeds_cap_even_with_many_weeks() -> None:
    """52 semanas × 7 dias × 15 exercícios, nomes de 80 caracteres: a linha
    de adesão compacta (as últimas semanas mais o total) e o texto cabe no
    teto. Além do domínio, quando nem o último degrau de compactação cabe: o
    texto é cortado no teto, com a marca explícita."""
    text, _ = _big_text(days=7, per_day=15, weeks=52, sets_per_exercise=1)

    assert len(text) <= LLM_TEXT_MAX
    assert "volta 52: 7/7" in text  # as voltas recentes continuam, uma a uma
    assert "volta 1: 7/7" not in text  # as antigas viraram o total
    assert "total 364/364" in text

    beyond, _ = _big_text(days=7, per_day=15, weeks=300, sets_per_exercise=1)

    assert len(beyond) <= LLM_TEXT_MAX  # nem o último degrau cabia: cortou
    assert beyond.endswith("(resumo cortado)")


def test_the_compact_adherence_total_counts_only_closed_turns() -> None:
    """52 semanas com a última em andamento (3 dos 7 treinos): o total da
    adesão compacta soma só as voltas fechadas — 51 voltas × 7 treinos dão
    357/357, escrito à mão; a volta 52, em andamento, não entra no total."""
    text, _ = _big_text(days=7, per_day=15, weeks=52, sets_per_exercise=1, last_week_done=3)

    assert "volta 52: em andamento" in text
    assert "total 357/357" in text


def test_series_plural(catalog) -> None:
    """«1 série», «2 séries» — e «1 treino», «2 treinos»: os números do texto
    concordam com o substantivo, na cabeça do balanço, no fora do plano e na
    linha das séries órfãs."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=1)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH, sets=1)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    segunda = session(DAY_SEG, at(START))
    quarta1 = session(DAY_QUA, at(date(2026, 10, 28)))
    quarta2 = session(DAY_QUA, at(date(2026, 11, 4)))
    logs = [
        *logs_for(segunda, SQUAT_ID, [serie(8, 2, 60)]),
        *logs_for(segunda, DEADBUG_ID, [serie(10, 2)]),  # fora do plano: 1 série
        # órfã na mesma sessão: 1 série ignorada
        log(
            segunda.id,
            SQUAT_ID,
            when=segunda.datetime_start + timedelta(hours=2),
            reps=8,
            rir=2,
            weight=50,
            routine=None,
            slot_entry=None,
        ),
        *logs_for(quarta1, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(quarta2, BENCH_ID, [serie(10, 2, 40)]),
    ]

    summary = _summary(catalog, [segunda, quarta1, quarta2], logs, date(2026, 11, 5), plan_obj)
    text = to_llm_text(summary)

    assert f"{catalog.get(SQUAT).name}: 1 treino, 1/1 série" in text
    assert f"{catalog.get(BENCH).name}: 2 treinos, 2/2 séries" in text
    assert "Fora do plano: Dead bug (1 série)" in text
    assert "1 série sem vínculo com o plano foi ignorada." in text
    assert "1 treinos" not in text
    assert "1 séries" not in text
    assert "foram ignoradas" not in text


# --- T-080: o trabalho além da versão treinada não some --------------------------


def test_workout_line_mentions_exercises_beyond_trained_version(catalog) -> None:
    """Agachamento da completa feito num treino que só teve o supino da curta:
    o trabalho a mais não some — a linha do treino diz «+1 além da versão».
    Treino sem nada além da versão não ganha marca nenhuma."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, BENCH, version=WorkoutVersion.SHORT),
            prescription(catalog, PULLUP, version=WorkoutVersion.MEDIUM),
            prescription(catalog, SQUAT, version=WorkoutVersion.FULL, sets=3),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino1 = session(DAY_SEG, at(date(2026, 10, 26)))
    treino2 = session(DAY_SEG, at(date(2026, 11, 2)))
    logs = [
        *logs_for(treino1, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(treino2, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(treino2, SQUAT_ID, [serie(8, 2, 60)]),
    ]

    summary = _summary(catalog, [treino1, treino2], logs, date(2026, 11, 3), plan_obj)
    text = to_llm_text(summary)
    (linha1,) = [linha for linha in text.splitlines() if linha.startswith("- 26/10")]
    (linha2,) = [linha for linha in text.splitlines() if linha.startswith("- 02/11")]

    assert "versão curta" in linha1
    assert "além da versão" not in linha1  # sem nada além, a linha não muda
    assert "versão curta, +1 além da versão" in linha2


# --- T-097: o literal sem anotação e o NOTE_MAX público ---------------------------


def test_a_summary_without_notes_matches_the_literal_text(catalog) -> None:
    """Uma volta, dois treinos, sem anotação nenhuma: o texto sai como o
    literal abaixo, escrito à mão — qualquer linha a mais (até vazia) ou a
    menos falha. A volta em andamento aparece como «em andamento» e o
    cabeçalho traz os dias de calendário só como informação (T-170)."""
    segunda = session(DAY_SEG, at(START))
    sexta = session(DAY_SEX, at(START + timedelta(days=4)))
    logs = [
        *logs_for(segunda, SQUAT_ID, [serie(10, None, 60)] * 3),  # sem RIR: sem marcas
        *logs_for(sexta, PLANK_ID, [serie(40), serie(40)]),
    ]

    summary = _summary(catalog, [segunda, sexta], logs, START)

    assert to_llm_text(summary) == (
        "Progresso no plano iniciado em 26/10/2026: hoje é 26/10/2026, "
        "volta 1 decorrida, 1 dia de calendário.\n"
        "Adesão por volta: volta 1: em andamento\n"
        "Treinos:\n"
        "- 26/10 (segunda): 1/1 exercício, versão completa, impressão 3\n"
        "- 30/10 (sexta): 1/1 exercício, versão completa, impressão 3\n"
        "Balanço por exercício:\n"
        "- Agachamento livre com barra: 1 treino, 3/3 séries\n"
        "- Prancha frontal: 1 treino, 2/3 séries, 80,0 s no total"
    )


def test_progress_package_exports_note_max() -> None:
    """O teto da anotação é público no pacote, ao lado de ``LLM_TEXT_MAX`` e
    ``NO_HISTORY_TEXT``."""
    from coach.progress import NOTE_MAX

    assert NOTE_MAX == 1000


# --- T-123: lados e alternativas no texto -------------------------------------------

LUNGE = UUID("8a3e08ab-4e97-4aee-897a-60d8693b9b43")  # Agachamento em passada com halteres
LUNGE_ID = 305
GOBLET = UUID("b7c6a444-90ea-4f5b-9fea-748311606eaa")  # Agachamento taça com halter
GOBLET_ID = 424
LEFT_ENTRY, RIGHT_ENTRY = 31, 32
SLOT = 7

#: O mapa das entradas de lado do afundo, como ``entry_sides`` montaria.
SIDES = {
    LEFT_ENTRY: SideEntry(side=EntrySide.LEFT, slot=SLOT, exercise=LUNGE_ID),
    RIGHT_ENTRY: SideEntry(side=EntrySide.RIGHT, slot=SLOT, exercise=LUNGE_ID),
}

#: O mapa de ids com o afundo e a taça, que o catálogo mini não traz em ``WGER_IDS``.
IDS_WITH_SIDES = {**WGER_IDS, LUNGE_ID: LUNGE, GOBLET_ID: GOBLET}


def _side_sets(treino, left, right, *, weight=None):
    """Séries de lado do afundo numa sessão: as da esquerda e as da direita,
    pela ordem, com o peso de cada lado quando dado (``(esquerda, direita)``)."""
    left_weight, right_weight = weight if weight is not None else (None, None)
    logs, minute = [], 0
    for reps in left:
        logs.append(
            log(
                treino.id,
                LUNGE_ID,
                when=treino.datetime_start.replace(minute=minute),
                slot_entry=LEFT_ENTRY,
                reps=reps,
                weight=left_weight,
            )
        )
        minute += 1
    for reps in right:
        logs.append(
            log(
                treino.id,
                LUNGE_ID,
                when=treino.datetime_start.replace(minute=minute),
                slot_entry=RIGHT_ENTRY,
                reps=reps,
                weight=right_weight,
            )
        )
        minute += 1
    return logs


def _side_text(catalog, treino, left, right, *, sets=3, weight=None):
    """O texto da IA de um plano de afundo com as séries de lado já juntadas
    (o pareamento é o do serviço: ``pair_side_logs`` com o mapa das entradas)."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, LUNGE, sets=sets)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    sets_of_sides = _side_sets(treino, left, right, weight=weight)
    paired, balances = pair_side_logs(sets_of_sides, SIDES)
    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        [treino],
        paired,
        catalog,
        START,
        wger_exercise_ids=IDS_WITH_SIDES,
        day_plans={
            DAY_SEG: plan_obj.days[0],
            DAY_QUA: plan_obj.days[1],
            DAY_SEX: plan_obj.days[2],
        },
        side_balances=balances,
    )
    return to_llm_text(summary)


def test_the_text_shows_the_side_line_under_the_exercise(catalog) -> None:
    """Os quatro literais do aceite, logo abaixo da linha do exercício, com
    dois espaços de recuo — as médias como vêm, o percentual como vem."""
    # com diferença, em repetições: média 8,0 contra 10,0 → esquerda 20% abaixo
    text = _side_text(catalog, session(DAY_SEG, at(START)), [8, 8, 8], [10, 10, 10])
    assert (
        "- Agachamento em passada com halteres: 1 treino, 3/3 séries\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)"
    ) in text

    # medida de carga: 16 kg × 10 contra 20 kg × 10 → 160,0 contra 200,0 → 20%
    text = _side_text(
        catalog, session(DAY_SEG, at(START)), [10], [10], sets=1, weight=(16, 20)
    )
    assert (
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 160,0 · direita 200,0 kg×rep por série (esquerda 20% abaixo)"
    ) in text

    # sem diferença: médias 9,0 e 9,0 → iguais
    text = _side_text(catalog, session(DAY_SEG, at(START)), [9], [9], sets=1)
    assert (
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 9,0 · direita 9,0 rep por série (iguais)"
    ) in text

    # com série sem par: 3 da esquerda, 2 da direita → 2 feitas, 1 sem par
    text = _side_text(catalog, session(DAY_SEG, at(START)), [8, 8, 8], [10, 10])
    assert (
        "- Agachamento em passada com halteres: 1 treino, 2/3 séries\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo); "
        "1 série sem par"
    ) in text


def test_the_side_line_of_an_exercise_trained_on_one_side_only(catalog) -> None:
    """Falta a média de um lado (só um treinou): o lado sem série sai «—», o
    parêntese diz «sem comparação» — igualdade é uma medida, e aqui não houve
    — e as séries sem par fecham a linha; nos dois lados (decisão do
    arquiteto de 19/11/2026 à pergunta S1 do parecer)."""
    # só a esquerda treinou
    text = _side_text(catalog, session(DAY_SEG, at(START)), [10, 10], [], sets=2)

    assert (
        "- Agachamento em passada com halteres: 0 treinos, 0/2 séries\n"
        "  Lados: esquerda 10,0 · direita — rep por série (sem comparação); 2 séries sem par"
    ) in text

    # só a direita treinou
    text = _side_text(catalog, session(DAY_SEG, at(START)), [], [10, 10], sets=2)

    assert (
        "- Agachamento em passada com halteres: 0 treinos, 0/2 séries\n"
        "  Lados: esquerda — · direita 10,0 rep por série (sem comparação); 2 séries sem par"
    ) in text


def test_the_side_line_is_omitted_without_a_mean_on_either_side(catalog) -> None:
    """Nenhuma média dos dois lados (séries de lado sem repetição nenhuma):
    sem o que medir, a linha de lados não sai — o exercício fica só com a
    linha dele."""
    text = _side_text(catalog, session(DAY_SEG, at(START)), [None], [None], sets=1)

    assert "- Agachamento em passada com halteres: 1 treino, 1/1 série" in text
    assert "  Lados: " not in text


def _alternative_text(catalog, swapped, *, ids=None):
    """O texto da IA de um plano de agachamento cujas séries foram feitas com
    um exercício trocado (``swapped``: id do exercício usado por treino)."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    sessions, logs = [], []
    for week, used_id in enumerate(swapped):
        treino = session(DAY_SEG, at(START + timedelta(days=7 * week)))
        sessions.append(treino)
        logs.append(
            log(treino.id, used_id, when=treino.datetime_start, reps=10, slot_entry=25)
        )
    logs, uses = reattribute_alternative_logs(logs, {25: SQUAT_ID})
    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        sessions,
        logs,
        catalog,
        START + timedelta(days=7 * len(swapped) - 1),
        wger_exercise_ids=ids or IDS_WITH_SIDES,
        day_plans={
            DAY_SEG: plan_obj.days[0],
            DAY_QUA: plan_obj.days[1],
            DAY_SEX: plan_obj.days[2],
        },
        alternative_uses=uses,
    )
    return to_llm_text(summary)


def test_the_text_shows_the_alternative_line_with_the_catalog_name(catalog) -> None:
    """O nome é o do catálogo e a conta é a dos treinos em que a alternativa
    foi usada: taça com halter em dois treinos → «(2 treinos)»."""
    text = _alternative_text(catalog, [GOBLET_ID, GOBLET_ID])

    assert (
        "- Agachamento livre com barra: 2 treinos, 2/6 séries\n"
        "  Feito com alternativa: Agachamento taça com halter (2 treinos)"
    ) in text


def test_an_alternative_outside_the_catalog_is_another_exercise(catalog) -> None:
    """Exercício trocado que não está no catálogo sai como «outro exercício»."""
    text = _alternative_text(catalog, [999])

    assert "  Feito com alternativa: outro exercício (1 treino)" in text


def test_two_alternatives_share_the_line_separated_by_semicolon(catalog) -> None:
    """Duas alternativas diferentes saem na mesma linha, separadas por «; »."""
    text = _alternative_text(catalog, [GOBLET_ID, LUNGE_ID])

    assert (
        "  Feito com alternativa: Agachamento taça com halter (1 treino); "
        "Agachamento em passada com halteres (1 treino)"
    ) in text


def test_the_ceiling_holds_with_side_and_alternative_lines_in_every_exercise() -> None:
    """Toda linha de balanço com as duas linhas novas embaixo, 40 semanas: o
    texto não passa do teto; as semanas antigas dobram em agregado antes de
    qualquer perda no balanço, e as linhas novas sobrevivem com o exercício."""
    text, _ = _big_text(days=5, per_day=5, weeks=40, sides_and_alternatives=True)

    assert len(text) <= LLM_TEXT_MAX
    assert "Volta 1:" in text  # as voltas antigas dobraram antes do balanço ceder
    assert "  Lados: " in text  # a linha de lado segue a linha do exercício dela
    assert "  Feito com alternativa: " in text


def test_the_compact_balance_keeps_the_new_lines_of_every_exercise() -> None:
    """O formato compacto do balanço (50 exercícios, o degrau que a troca das
    semanas não resolve mais) mantém cada exercício com as linhas de lados e
    de alternativa logo abaixo: nenhuma linha nova some no compacto e nunca
    fica uma delas sem o exercício em cima."""
    text, entries = _big_text(days=5, per_day=10, weeks=40, sides_and_alternatives=True)

    assert len(text) <= LLM_TEXT_MAX
    # o balanço desceu ao formato compacto (legenda) e as voltas antigas
    # dobraram em agregado, na forma compacta delas, antes disso
    assert "Balanço por exercício (t = treinos" in text
    assert "Volta 1: 5 treinos" in text

    lines = text.splitlines()
    (start,) = (
        index for index, line in enumerate(lines) if line.startswith("Balanço por exercício (")
    )
    balance = lines[start + 1 :]
    exercise_lines = [line for line in balance if line.startswith("- ")]
    assert len(exercise_lines) == len(entries)  # nenhum exercício se perdeu
    for index, line in enumerate(balance):
        if line.startswith("- "):
            assert balance[index + 1].startswith("  Lados: "), line
            assert balance[index + 2].startswith("  Feito com alternativa: "), line
        else:  # no balanço só há linhas de exercício e as duas linhas novas
            assert line.startswith(("  Lados: ", "  Feito com alternativa: ")), line


def test_a_summary_without_sides_or_alternatives_is_unchanged(catalog) -> None:
    """Guarda (nasce verde): um resumo em que nenhuma série é de entrada de
    lado nem de exercício trocado sai igual ao de hoje, caractere por
    caractere — a ligação (reatribuição + pareamento, com os mapas da
    estrutura) é identidade nessas entradas. O literal é o mesmo do T-097."""
    structure = {
        "days": [
            {
                "id": DAY_SEG,
                "is_rest": False,
                "order": 1,
                "slots": [
                    {
                        "id": 19,
                        "entries": [
                            {"id": 25, "exercise": SQUAT_ID, "comment": "[completa]"},
                            {"id": 28, "exercise": PLANK_ID, "comment": "[completa]"},
                        ],
                    }
                ],
            }
        ]
    }
    segunda = session(DAY_SEG, at(START))
    sexta = session(DAY_SEX, at(START + timedelta(days=4)))
    logs = [
        # agachamento na entrada 25 (3 séries sem RIR: sem marcas) e prancha na 28
        *[
            log(segunda.id, SQUAT_ID, when=segunda.datetime_start, reps=10, weight=60)
            for _ in range(3)
        ],
        *[
            log(sexta.id, PLANK_ID, when=sexta.datetime_start, reps=40, slot_entry=28)
            for _ in range(2)
        ],
    ]
    logs, uses = reattribute_alternative_logs(logs, entry_exercise_map(structure))
    logs, balances = pair_side_logs(logs, entry_sides(structure))
    assert uses == [] and balances == []  # o pipeline é identidade aqui

    summary = _summary(catalog, [segunda, sexta], logs, START)

    assert to_llm_text(summary) == (
        "Progresso no plano iniciado em 26/10/2026: hoje é 26/10/2026, "
        "volta 1 decorrida, 1 dia de calendário.\n"
        "Adesão por volta: volta 1: em andamento\n"
        "Treinos:\n"
        "- 26/10 (segunda): 1/1 exercício, versão completa, impressão 3\n"
        "- 30/10 (sexta): 1/1 exercício, versão completa, impressão 3\n"
        "Balanço por exercício:\n"
        "- Agachamento livre com barra: 1 treino, 3/3 séries\n"
        "- Prancha frontal: 1 treino, 2/3 séries, 80,0 s no total"
    )


# --- T-125: check-in, fechamento e carga em texto -----------------------------------


def _wellness_of(
    treino,
    *,
    sleep: int | None = None,
    energy: int | None = None,
    pre_pain: Pain | None = None,
    effort: int | None = None,
    post_pain: Pain | None = None,
) -> dict[UUID, SessionWellness]:
    """O mapa sessão → wellness que ``wellness_by_session`` montaria: o
    check-in e o fechamento existem só quando algo foi respondido no momento
    («não respondido» é distinto de «sem dor», SPEC-005)."""
    check_in = (
        CheckIn(sleep=sleep, energy=energy, pains=(pre_pain,) if pre_pain else ())
        if sleep is not None or energy is not None or pre_pain is not None
        else None
    )
    closing = (
        Closing(effort=effort, pains=(post_pain,) if post_pain else ())
        if effort is not None or post_pain is not None
        else None
    )
    return {treino.id: SessionWellness(check_in=check_in, closing=closing)}


def test_the_text_shows_check_in_and_closing_before_the_feedback() -> None:
    """O bloco do aceite: a linha do treino seguida, nesta ordem e com dois
    espaços de recuo, da linha do check-in, da do fechamento e da do feedback
    — as duas linhas novas são as que ``wellness_lines`` devolve."""
    entries = [_entry(i) for i in range(10)]
    catalog = Catalog(entries)
    plan_obj = plan(
        day(Weekday.MONDAY, *(prescription(catalog, entry.uuid) for entry in entries)),
        day(Weekday.WEDNESDAY, prescription(catalog, entries[0].uuid)),
        day(Weekday.FRIDAY, prescription(catalog, entries[1].uuid)),
    )
    start = date(2026, 11, 16)  # segunda-feira
    treino = session(
        DAY_SEG,
        at(start),
        impression="2",
        notes="não achei o bosu, por isso não fiz o equilíbrio.",
    )
    ids_by_uuid = {entry.uuid: 2000 + i for i, entry in enumerate(entries)}
    logs = [
        log(
            treino.id,
            ids_by_uuid[entry.uuid],
            when=treino.datetime_start,
            reps=10,
            rir=2,
            weight=60,
        )
        for entry in entries[:9]
    ]
    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=start),
        [treino],
        logs,
        catalog,
        start,
        wger_exercise_ids={local: uuid for uuid, local in ids_by_uuid.items()},
        day_plans={
            DAY_SEG: plan_obj.days[0],
            DAY_QUA: plan_obj.days[1],
            DAY_SEX: plan_obj.days[2],
        },
        wellness=_wellness_of(
            treino,
            sleep=4,
            energy=3,
            pre_pain=Pain(
                intensity=2,
                region=BodyRegion.SHOULDER,
                side=Side.RIGHT,
                moment=Moment.PRE,
            ),
            effort=7,
            post_pain=Pain(intensity=0, moment=Moment.POST),
        ),
    )

    text = to_llm_text(summary)

    assert (
        "- 16/11 (segunda): 9/10 exercícios, impressão 2\n"
        "  Check-in: sono 4/5, energia 3/5, dor 2/10 (ombro, direito)\n"
        "  Fechamento: esforço 7/10, sem dor\n"
        "  Feedback do aluno: «não achei o bosu, por isso não fiz o equilíbrio.»"
    ) in text


def test_a_workout_with_only_a_closing_shows_only_that_line(catalog) -> None:
    """Só o fechamento foi respondido: sai só a linha dele, entre a linha do
    treino e a do feedback — sem linha de check-in e sem «sem dado» no lugar
    dela."""
    treino = session(DAY_SEG, at(START), notes="treino pesado, mas feito")
    logs = logs_for(treino, SQUAT_ID, [serie(10, 2, 60)])

    summary = _summary(
        catalog,
        [treino],
        logs,
        START,
        wellness=_wellness_of(
            treino, effort=7, post_pain=Pain(intensity=0, moment=Moment.POST)
        ),
    )

    text = to_llm_text(summary)

    assert (
        "- 26/10 (segunda): 1/1 exercício, versão completa, impressão 3\n"
        "  Fechamento: esforço 7/10, sem dor\n"
        "  Feedback do aluno: «treino pesado, mas feito»"
    ) in text
    assert "  Check-in:" not in text


def test_the_text_shows_the_text_load_under_the_exercise(catalog) -> None:
    """A frase de ``describe_text_loads``, com a inicial maiúscula, logo
    abaixo da linha do exercício que tem série com carga em texto, com dois
    espaços de recuo."""
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, SQUAT_ID, [serie(10, None, 60)])  # sem RIR: sem marcas

    summary = _summary(
        catalog,
        [treino],
        logs,
        START,
        text_loads={SQUAT_ID: "carga em texto: «elástico verde» → «elástico azul»"},
    )

    text = to_llm_text(summary)

    assert (
        "- Agachamento livre com barra: 1 treino, 1/3 séries\n"
        "  Carga em texto: «elástico verde» → «elástico azul»"
    ) in text


def test_the_compact_balance_keeps_the_text_load_line() -> None:
    """Guarda (nasce verde): no balanço compacto — o degrau da escada em que
    as semanas já dobraram e o formato abreviou — a linha de carga em texto
    continua no texto, colada no exercício dela: a linha da carga segue a
    regra do balanço, que nunca é cortado (T-125, RF-20)."""
    text, entries = _big_text(
        days=5,
        per_day=15,
        weeks=40,
        text_load="carga em texto: «elástico verde»",
    )

    assert len(text) <= LLM_TEXT_MAX
    assert "(resumo cortado)" not in text  # o teto sem chegar ao corte
    # o resumo desceu ao degrau do balanço compacto, com a legenda dele
    assert "Balanço por exercício (t = treinos" in text
    lines = text.splitlines()
    (index,) = (
        i for i, line in enumerate(lines) if line == "  Carga em texto: «elástico verde»"
    )
    assert lines[index - 1].startswith("- ")  # junto da linha do exercício


def test_the_ceiling_holds_with_wellness_lines_in_every_workout() -> None:
    """O pior caso com as linhas novas: toda sessão de 40 semanas com
    check-in (dor com a nota no teto dela) e fechamento — o texto nunca passa
    do teto, as semanas antigas dobram em agregado antes de qualquer perda no
    balanço e as linhas sobrevivem nos treinos que ficam."""
    text, _ = _big_text(days=5, per_day=5, weeks=40, sets_per_exercise=1, wellness=True)

    assert len(text) <= LLM_TEXT_MAX
    assert "Volta 1:" in text  # as voltas antigas dobraram em agregado
    assert "  Check-in: " in text
    assert "  Fechamento: " in text


def test_a_folded_week_loses_its_wellness_lines_with_its_workouts(catalog) -> None:
    """As linhas de check-in e de fechamento são do treino: a semana dobrada
    em agregado as perde junto com a linha do treino dela, como já acontece
    com o feedback — as semanas recentes conservam as suas."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
        day(Weekday.FRIDAY, prescription(catalog, PLANK, range_min=30, range_max=60)),
    )
    sessions, logs = [], []
    day_ids = [DAY_SEG, DAY_QUA, DAY_SEX, DAY_SEG, DAY_QUA]
    wellness = {}
    for week in range(6):
        for i, day_id in enumerate(day_ids):
            when = at(START + timedelta(days=7 * week + i))
            note = f"feedback da semana {week + 1:02d} treino {i}" + "x" * 900
            treino = session(day_id, when, notes=note)
            sessions.append(treino)
            wellness.update(
                _wellness_of(
                    treino,
                    sleep=4,
                    energy=4,
                    pre_pain=Pain(intensity=week + 1, moment=Moment.PRE),
                    effort=week + 1,
                )
            )
            logs.extend(logs_for(treino, 615, [serie(10, 2, 60)]))

    summary = _summary(
        catalog, sessions, logs, START + timedelta(days=41), plan_obj, wellness=wellness
    )
    text = to_llm_text(summary)

    assert len(text) <= LLM_TEXT_MAX
    assert "Volta 1:" in text  # a volta mais antiga dobrou em agregado
    assert "  Check-in: sono 4/5, energia 4/5, dor 1/10" not in text
    assert "  Fechamento: esforço 1/10" not in text
    assert "  Check-in: sono 4/5, energia 4/5, dor 6/10" in text
    assert "  Fechamento: esforço 6/10" in text


def test_a_summary_without_wellness_or_text_loads_is_unchanged(catalog) -> None:
    """Guarda (nasce verde): um resumo sem medição de check-in ou fechamento
    e sem série com carga em texto sai igual ao de hoje, caractere por
    caractere — o literal é o do T-097, escrito à mão, e qualquer linha a
    mais (até um «Fechamento: sem dado» sem medição) ou a menos o derruba."""
    segunda = session(DAY_SEG, at(START))
    sexta = session(DAY_SEX, at(START + timedelta(days=4)))
    logs = [
        *logs_for(segunda, SQUAT_ID, [serie(10, None, 60)] * 3),  # sem RIR: sem marcas
        *logs_for(sexta, PLANK_ID, [serie(40), serie(40)]),
    ]

    summary = _summary(catalog, [segunda, sexta], logs, START)

    assert to_llm_text(summary) == (
        "Progresso no plano iniciado em 26/10/2026: hoje é 26/10/2026, "
        "volta 1 decorrida, 1 dia de calendário.\n"
        "Adesão por volta: volta 1: em andamento\n"
        "Treinos:\n"
        "- 26/10 (segunda): 1/1 exercício, versão completa, impressão 3\n"
        "- 30/10 (sexta): 1/1 exercício, versão completa, impressão 3\n"
        "Balanço por exercício:\n"
        "- Agachamento livre com barra: 1 treino, 3/3 séries\n"
        "- Prancha frontal: 1 treino, 2/3 séries, 80,0 s no total"
    )
