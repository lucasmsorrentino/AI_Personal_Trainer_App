"""Conteúdo do catálogo real de exercícios (T-017).

`catalog/exercises.yaml` é produto: cerca de 60 exercícios curados, cada um com a
UUID **real** do wger e o nome do wger anotado ao lado (spec § Catálogo de
exercícios). Estes testes exigem o conteúdo mínimo para as regras de equilíbrio
da spec (§ Estrutura do mesociclo) serem satisfazíveis em dois conjuntos de
equipamento: academia completa e só halteres + peso corporal.
"""

import re
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from coach.catalog.loader import load_catalog
from coach.domain.vocab import (
    Equipment,
    Implement,
    Level,
    MobilityRegion,
    MovementPattern,
    Unit,
)
from coach.validation.catalog_check import requires_alternative

REPO = Path(__file__).resolve().parents[2]
CATALOGO = REPO / "catalog" / "exercises.yaml"
README = REPO / "catalog" / "README.md"

WGER_API = "https://wger.de/api/v2/exerciseinfo/"

ACADEMIA_COMPLETA = frozenset(Equipment)
HALTERES_E_CORPO = frozenset({Equipment.DUMBBELLS})

# Decisão do arquiteto (08/11/2026): puxada vertical exige barra, polia ou
# elástico; só com halteres sobra uma opção. As remadas permitem puxar >= empurrar.
MINIMO_PUXAR_VERTICAL_SO_COM_HALTERES = 1

# Equipamento que a **execução** do exercício exige, conferido na descrição da
# UUID no wger — o array `equipment` da API omite, por exemplo, o banco de
# vários exercícios sentados/deitados (achado 1 da revisão do T-017). A entrada
# tem de existir no catálogo e declarar todo o equipamento listado aqui.
EQUIPAMENTO_DA_EXECUCAO: dict[str, frozenset[Equipment]] = {
    # Imagem oficial: sentado no banco, antepés sobre anilha, halteres nos joelhos.
    "6995c30a-037f-4de3-ac4a-45384a1f38f9": frozenset(
        {Equipment.DUMBBELLS, Equipment.BENCH, Equipment.PLATES}
    ),
    # Imagem oficial: costas superiores apoiadas no banco.
    "af77220c-098c-47c2-9f8c-92a651998903": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # Imagem oficial: mão apoiada no banco; curamos essa execução assistida.
    "a630de17-9170-434c-b486-96a6b8705506": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # Tradução ucraniana: deitado longitudinal/transversalmente no banco.
    "9ccd53e0-8392-4e61-91aa-e4e5f4ea339c": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # Descrição: segurar apoio estável à frente; variante curada usa rack.
    "f9e06649-21ec-47a0-b73c-0a79f046f1c7": frozenset({Equipment.RACK}),
    # "Sit on a bench, the back rest should be almost vertical" (EN)
    "87affa4b-395b-437c-9581-2bd20ea5aa7c": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # "Sit on a bench with your back supported" (EN)
    "f24cb758-9c0d-42d4-ad9e-6025c527dd13": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # "oberen Rücken auf eine Hantelbank" (DE) — costas no banco
    "7cc24acf-3fc9-4d14-a461-cd00d1d18f0e": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # "lege dich auf eine Bank" (DE) — deitado no banco
    "95d226ad-3bf7-4cd6-aa64-2f26b526d8b6": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # "Halte ein Gewicht in einer Hand" (DE) — peso na mão
    "d9f6c15a-b224-4ef6-93e9-fd6509b66add": frozenset({Equipment.DUMBBELLS}),
    # desenvolvimento unilateral em pé, sem banco (entrada nova)
    "9dfce8f0-39fc-4204-9f84-500ec42074e9": frozenset({Equipment.DUMBBELLS}),
    # T-175, entradas do spike. Descrição: «Anchor a resistance band low behind you, for example at
    # the bottom of a rack» (o array da API vem vazio).
    "fcdc26c0-a20d-4b93-a629-2a3a15eae426": frozenset({Equipment.RESISTANCE_BAND, Equipment.RACK}),
    # Array da API: elástico.
    "29a361d5-1300-4fb4-90d6-d6350bec9cb9": frozenset({Equipment.RESISTANCE_BAND}),
    # «Stand facing away from a bench» e o pé de trás apoiado nele.
    "26168c76-5e2a-4321-8755-5ca42bd341ad": frozenset({Equipment.BENCH}),
    # «place your elbows on the bench»
    "302e02df-4270-4a0b-8c5d-b743cdb06fc9": frozenset({Equipment.BENCH}),
    # «Attach a rope to a pulley station» (polia)
    "d7a418d4-d0cb-4f85-8a7c-1e9d97152cbd": frozenset({Equipment.CABLE}),
    # «attach a rope to the lowest pulley setting» (polia)
    "821e289e-bd39-4410-b436-6f2a43bc3649": frozenset({Equipment.CABLE}),
    # Array da API: elástico.
    "b5529305-04a2-4ca2-af6a-4a67d3e4aca4": frozenset({Equipment.RESISTANCE_BAND}),
    # Variante curada do spike: step-up com halteres no banco (o texto do wger fala em barra).
    "591992cb-48ee-4b39-b790-e05b4a2c11e3": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    # «Place a barbell on the floor at your feet»; as anilhas fazem parte da barra montada.
    "a6bced3c-72f5-42a3-9438-5569d46f49fd": frozenset({Equipment.BARBELL, Equipment.PLATES}),
    # «Hold the handles»: fita de suspensão.
    "069711c7-565a-4abb-90a7-614f66dd9dc3": frozenset({Equipment.SUSPENSION_TRAINER}),
    # Array da API: kettlebell.
    "768e0703-a04d-4d97-89ce-a49cd6be2b06": frozenset({Equipment.KETTLEBELL}),
    # «One arm bent over row on cable»
    "6b6c69bc-0b1e-4b2f-ab61-4945eb18047e": frozenset({Equipment.CABLE}),
    # «Using a landmine attachment … barbell»; as anilhas fazem parte da barra montada.
    "7ae1aca7-cdd4-4a81-b22c-f31778462b6b": frozenset({Equipment.BARBELL, Equipment.PLATES}),
    # guardas: execuções que já declaram tudo (nascem verdes de propósito)
    "19a289c0-33af-4055-bb34-3570c2975d3d": frozenset(
        {Equipment.BARBELL, Equipment.PLATES, Equipment.BENCH}
    ),
    "94a5c406-7bcd-47f3-9687-bdf92a763932": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
    "7ce489d2-1948-46de-aa80-277b2ca737aa": frozenset({Equipment.BENCH}),
    "57e17672-52b9-43cf-8d0d-4b3f06a0c0d0": frozenset({Equipment.DUMBBELLS, Equipment.BENCH}),
}

# Cobertura de equilíbrio por base (decisão do arquiteto, 08/11/2026): o
# teste exige, em cada conjunto de equipamento, uma entrada curada em apoio
# duplo e uma unipodal. Os degraus do meio da progressão — base escalonada e
# olhos fechados — não são entradas do catálogo: a spec § Progressão
# (docs/spec.md:206) os põe na progressão «por dificuldade» do mesmo
# exercício, e o planejador anota a base na prescrição, como o lado do
# unilateral (T-009). A conferência é por UUID curada, verificada na execução
# no wger — o nome não basta (achado 2 da revisão: um split squat não é
# sustentação bilateral por tempo).
EQUILIBRIO_POR_BASE: dict[str, set[str]] = {
    "apoio duplo": {"c8f951dd-94e0-4548-bbed-3b7bc883f7ba"},  # wger: Snap Down
    "unipodal": {
        "f9880802-e5bd-4143-97f6-d0ee82ba9dd2",  # wger: Single-Leg Balance with Eyes Closed
        "d229de41-3533-489f-8460-08a6e3daa25a",  # wger: Single-Leg Balance with Kettlebell Circles
    },
}

# A anotação da fonte fica na própria linha da uuid: `# wger: Nome no wger`
# ou `# fonte: …` para o que não existe no wger.
LINHA_UUID = re.compile(
    r'^\s*- uuid:\s*"([0-9a-fA-F-]{36})"\s*(?:#\s*(wger|fonte):\s*(.+?))?\s*$',
    re.MULTILINE,
)


def test_carrega() -> None:
    """O arquivo real existe, passa no carregador e tem 55–100 entradas.

    O teto subiu de 70 para 100 no T-175: o repertório de mobilidade por região e os substitutos
    de academia do spike (docs/spikes/repertorio-mobilidade-academia.md) entram no catálogo.
    """
    assert CATALOGO.exists(), "catalog/exercises.yaml não existe"
    catalog = load_catalog(CATALOGO)
    assert 55 <= len(catalog) <= 100, f"{len(catalog)} entradas; o aceite pede 55–100"


def test_only_these_four_exercises_alternate() -> None:
    """T-131: exatamente os quatro exercícios decididos pelo arquiteto são alternados."""
    catalog = load_catalog(CATALOGO)
    assert {entry.name for entry in catalog if entry.alternating} == {
        "Afundo caminhando com dois halteres",
        "Remada gorila alternada com dois halteres",
        "Remada do renegado com dois halteres",
        "Bird dog",
    }


def test_alternating_exercises_are_not_measured_in_seconds() -> None:
    """Alternância não pode ser medida em segundos enquanto não houver caso real."""
    catalog = load_catalog(CATALOGO)
    alternating_in_seconds = [
        entry.name for entry in catalog if entry.alternating and entry.unit == Unit.SECONDS
    ]

    assert not alternating_in_seconds, (
        "Alternado não pode ser medido em segundos: " + ", ".join(alternating_in_seconds)
    )


@pytest.mark.parametrize(
    ("nome", "equipamento"),
    [("academia completa", ACADEMIA_COMPLETA), ("halteres e peso corporal", HALTERES_E_CORPO)],
)
def test_cobertura_por_padrao(nome: str, equipamento: frozenset[Equipment]) -> None:
    """Cada padrão tem >= 2 opções, com a exceção autorizada de puxar vertical."""
    assert CATALOGO.exists(), "catalog/exercises.yaml não existe"
    disponiveis = load_catalog(CATALOGO).available(equipment=equipamento)
    faltas: list[str] = []

    for pattern in MovementPattern:
        if pattern == MovementPattern.CARRY:
            continue  # «carregar» só existe no vocabulário do motor (spec, Glossário; T-175)
        opcoes = [e for e in disponiveis if e.pattern == pattern]
        minimo = (
            MINIMO_PUXAR_VERTICAL_SO_COM_HALTERES
            if equipamento == HALTERES_E_CORPO and pattern == MovementPattern.VERTICAL_PULL
            else 2
        )
        if len(opcoes) < minimo:
            faltas.append(f"{pattern.value}: {len(opcoes)} opção(ões) com {nome}")

    unilaterais = {
        pattern.value: [
            e for e in disponiveis if e.pattern == pattern and e.laterality == "unilateral"
        ]
        for pattern in (MovementPattern.KNEE_DOMINANT, MovementPattern.HIP_DOMINANT)
    }
    for pattern, opcoes in unilaterais.items():
        if not opcoes:
            faltas.append(f"sem unilateral de {pattern} com {nome}")

    equilibrios = {e.uuid for e in disponiveis if e.pattern == MovementPattern.BALANCE}
    for base, uuids in EQUILIBRIO_POR_BASE.items():
        if not equilibrios & {UUID(u) for u in uuids}:
            faltas.append(f"equilíbrio sem opção de base {base} com {nome}")

    mobilidades = [e.name for e in disponiveis if e.pattern == MovementPattern.MOBILITY]
    for regiao in ("tornozelo", "quadril", "torácic"):
        if not any(regiao in n for n in mobilidades):
            faltas.append(f"mobilidade sem opção de {regiao} com {nome}")

    assert not faltas, "\n".join(faltas)


@pytest.mark.rede
def test_uuids_existem_no_wger() -> None:
    """Cada UUID anotada como wger resolve no wger.de; toda entrada traz a fonte."""
    assert CATALOGO.exists(), "catalog/exercises.yaml não existe"
    anotacoes = LINHA_UUID.findall(CATALOGO.read_text(encoding="utf-8"))
    assert anotacoes, "nenhuma entrada com uuid encontrada no YAML"

    sem_fonte = [uuid for uuid, tag, _ in anotacoes if not tag]
    assert not sem_fonte, f"entradas sem anotação de fonte (wger ou fonte): {sem_fonte}"

    do_wger = [(uuid, nome.strip()) for uuid, tag, nome in anotacoes if tag == "wger"]
    assert len(do_wger) >= 55, "o aceite pede 55–70 entradas; poucas anotadas como wger"

    problemas: list[str] = []
    with httpx.Client(timeout=15.0) as client:
        for uuid, nome in do_wger:
            resposta = client.get(WGER_API, params={"uuid": uuid, "limit": 1})
            if resposta.status_code != 200 or resposta.json().get("count") != 1:
                problemas.append(f"{uuid} («{nome}») não resolveu no wger.de")
    assert not problemas, "\n".join(problemas)


def test_readme_explica_o_catalogo() -> None:
    """O README traz o critério de escolha, as fontes e o caminho do PR."""
    assert README.exists(), "catalog/README.md não existe"
    texto = README.read_text(encoding="utf-8")
    for trecho in ("critério", "Fontes", "PR"):
        assert trecho.lower() in texto.lower(), f"README sem a seção esperada: {trecho}"


def test_readme_explica_base_como_progressao() -> None:
    """README: base escalonada e olhos fechados são progressão, não entrada.

    Decisão do arquiteto (08/11/2026) que encerrou o BLOQUEADO da 2ª volta: os
    degraus do meio da progressão de equilíbrio não viram entrada do catálogo;
    a spec (docs/spec.md:206) os põe na progressão «por dificuldade» do mesmo
    exercício, e o planejador anota a base na prescrição. O README explica
    isso em linguagem simples (o Lucas não domina a terminologia, P-10) e não
    pode mais falar em degrau pendente.
    """
    assert README.exists(), "catalog/README.md não existe"
    texto = README.read_text(encoding="utf-8")
    assert "escalonado" in texto, "README não menciona a base escalonada"
    assert "olhos fechados" in texto, "README não menciona os olhos fechados"
    assert "não são exercícios à parte" in texto, (
        "README não explica que os degraus do meio são progressão anotada no plano"
    )
    assert "pendente" not in texto.lower(), "ainda há nota de degrau pendente"


@pytest.mark.parametrize(("uuid", "exigido"), sorted(EQUIPAMENTO_DA_EXECUCAO.items()))
def test_equipamento_da_execucao_declarado(uuid: str, exigido: frozenset[Equipment]) -> None:
    """A entrada existe e declara todo o equipamento que a execução da UUID exige."""
    catalog = load_catalog(CATALOGO)
    entrada = next((e for e in catalog.entries if str(e.uuid) == uuid), None)
    assert entrada is not None, f"UUID curada {uuid} não está no catálogo"
    faltam = exigido - set(entrada.equipment)
    assert not faltam, (
        f"«{entrada.name}» exige {sorted(e.value for e in faltam)} pela execução "
        "descrita na UUID do wger, mas não declara"
    )


def test_exercicio_que_exige_banco_fica_fora_do_cenario_somente_halteres() -> None:
    """Sem banco no perfil, as entradas que sentam/deitam no banco não aparecem."""
    catalog = load_catalog(CATALOGO)
    disponiveis = {e.uuid for e in catalog.available(equipment=HALTERES_E_CORPO)}
    vazaram = sorted(
        uuid
        for uuid, exigido in EQUIPAMENTO_DA_EXECUCAO.items()
        if Equipment.BENCH in exigido and UUID(uuid) in disponiveis
    )
    assert not vazaram, f"entradas que exigem banco disponíveis só com halteres: {vazaram}"


def test_agachamento_assistido_nao_e_equilibrio_bilateral() -> None:
    """O Supported Split Squat é agachamento unilateral por repetições.

    A descrição da UUID no wger manda descer/subir o quadril, completar as
    repetições e trocar de lado; ele não pode satisfazer o degrau escalonado
    da progressão de equilíbrio como sustentação bilateral em segundos
    (achado 2 da revisão do T-017).
    """
    catalog = load_catalog(CATALOGO)
    entrada = next(
        (e for e in catalog.entries if str(e.uuid) == "15cfef4a-471f-4a00-a3c3-973b15bd7cda"),
        None,
    )
    assert entrada is not None, "Supported Split Squat saiu do catálogo"
    assert entrada.pattern == MovementPattern.KNEE_DOMINANT, (
        "execução é agachamento (descer/subir o quadril), não sustentação de equilíbrio"
    )
    assert entrada.laterality == "unilateral", "a descrição manda trocar de lado"
    assert entrada.unit == "repeticoes", "a descrição manda completar repetições"


def test_rotacao_toracica_em_quatro_apoios_substitui_a_variante_com_bola() -> None:
    """A mobilidade torácica dispensa bola; o lado é anotado na prescrição."""
    catalog = load_catalog(CATALOGO)
    por_uuid = {str(e.uuid): e for e in catalog.entries}
    assert "d561c00c-436d-47d9-b647-222e7b637abd" not in por_uuid
    entrada = por_uuid.get("25854f7a-485a-4280-a0fa-f024655733b0")
    assert entrada is not None, "falta a rotação torácica em quatro apoios do wger"
    assert entrada.pattern == MovementPattern.MOBILITY
    assert entrada.laterality == "unilateral"
    assert entrada.unit == "repeticoes"
    assert entrada.equipment == ()
    assert entrada.suggested_method == "por_amplitude"


@pytest.mark.parametrize(
    ("uuid", "execucao"),
    [
        ("15cfef4a-471f-4a00-a3c3-973b15bd7cda", "com apoio na parede/cadeira"),
        ("fa5252d3-973c-4b35-9324-a02460545283", "meio ajoelhado"),
        ("164b83aa-195e-4eed-b820-b81df950d9bb", "ajoelhado ao lado da parede"),
    ],
)
def test_nome_informa_a_posicao_e_o_apoio_da_fonte(uuid: str, execucao: str) -> None:
    """O nome não promete execução deitada/em pé quando a fonte pede outra posição."""
    entrada = next(e for e in load_catalog(CATALOGO).entries if str(e.uuid) == uuid)
    assert entrada.laterality == "unilateral"
    assert execucao in entrada.name
    # Parede é ambiente; esses três exercícios não pedem equipamento adicional.
    assert entrada.equipment == ()


def name_is_safe_for_alternatives(name: str) -> bool:
    """Regra do nome de catálogo na lista de alternativas (SPEC-004, «Guardas»).

    Recusa « ou » como palavra (com espaço dos dois lados, no começo ou no fim
    do nome também), o caractere «·» e um número entre parênteses no fim.
    """
    if " ou " in f" {name} " or "·" in name:
        return False
    return re.search(r" \([0-9]+\)$", name) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Agachamento em passada com apoio na parede/cadeira", True),
        ("Rotação torácica em quatro apoios", True),
        ("Prancha ou ponte", False),
        ("ou Prancha", False),
        ("Prancha ou", False),
        ("Prancha · lateral", False),
        ("Prancha lateral (2)", False),
        ("Prancha lateral (curta)", True),
    ],
)
def test_name_rule_matches_examples(name: str, expected: bool) -> None:
    """A regra do ticket T-135 aceita e recusa os nomes da tabela, escrita à mão."""
    assert name_is_safe_for_alternatives(name) is expected


def test_no_catalog_name_breaks_the_alternatives_list() -> None:
    """Nenhum nome do catálogo cai na guarda de alternativas do mapeador (SPEC-004)."""
    catalog = load_catalog(CATALOGO)
    invalid_names = [
        f"«{e.name}» (uuid {e.uuid})"
        for e in catalog.entries
        if not name_is_safe_for_alternatives(e.name)
    ]
    assert not invalid_names, (
        "nomes que quebram a lista de alternativas:\n" + "\n".join(invalid_names)
    )


# --- T-175: repertório novo, região da mobilidade, saída das caminhadas, alternativas -----------

# A tabela do spike (docs/spikes/repertorio-mobilidade-academia.md, seções 1 a 3), escrita à mão:
# uuid → (padrão, lateralidade, unidade, nível, equipamento, região de mobilidade).
# Ficaram de fora, e o README do catálogo diz por quê: o que falta no wger; o que pede equipamento
# fora do vocabulário (bosu, roda abdominal, barra hexagonal, trenó); a rotação torácica meio
# ajoelhado (a UUID é a da variante com bola, que o T-017 tirou); o nórdico (avançado, fora do
# preparo); o engatinhar com halter (alternado, e os quatro alternados são decisão do T-131);
# as caminhadas com peso (saem do catálogo) e a remada em polia sentada no chão (a descrição
# no wger é de puxada).
EntradaDoSpike = tuple[str, str, str, str, tuple[str, ...], str | None]
ENTRADAS_DO_SPIKE: dict[str, EntradaDoSpike] = {
    # tornozelo
    "fcdc26c0-a20d-4b93-a629-2a3a15eae426": (
        "mobilidade", "unilateral", "repeticoes", "intermediario",
        ("elastico", "rack"), "tornozelo",
    ),
    "56631e7a-471a-469c-958a-c3ff78b1e73c": (
        "mobilidade", "unilateral", "segundos", "iniciante", (), "tornozelo",
    ),
    "29a361d5-1300-4fb4-90d6-d6350bec9cb9": (
        "mobilidade", "unilateral", "repeticoes", "iniciante", ("elastico",), "tornozelo",
    ),
    # quadril
    "26168c76-5e2a-4321-8755-5ca42bd341ad": (
        "mobilidade", "unilateral", "segundos", "intermediario", ("banco",), "quadril",
    ),
    "96a899ee-16a4-457d-8f66-efdd39fd38a0": (
        "mobilidade", "unilateral", "repeticoes", "intermediario", (), "quadril",
    ),
    "68f1efb8-e7d2-4a79-99bb-65f128e10a11": (
        "mobilidade", "unilateral", "repeticoes", "iniciante", (), "quadril",
    ),
    "a37001e9-b4b3-45db-8ee3-046f40350efa": (  # alongamento da rã
        "mobilidade", "bilateral", "segundos", "iniciante", (), "quadril",
    ),
    "df3a6900-55c1-435b-bcde-7510dc229b20": (  # alongamento da borboleta
        "mobilidade", "bilateral", "segundos", "iniciante", (), "quadril",
    ),
    # coluna torácica
    "302e02df-4270-4a0b-8c5d-b743cdb06fc9": (
        "mobilidade", "bilateral", "segundos", "iniciante", ("banco",), "coluna_toracica",
    ),
    "5c4065d5-5e0a-4155-92e5-34a080587a64": (
        "mobilidade", "bilateral", "repeticoes", "iniciante", (), "coluna_toracica",
    ),
    # ombro e escápula
    "f1946fd4-793d-47a5-b66f-599b7f53695d": (
        "mobilidade", "bilateral", "repeticoes", "iniciante", (), "ombro_escapula",
    ),
    "e044cd7d-ef86-4154-a3a8-bd01fc5535ab": (
        "mobilidade", "bilateral", "repeticoes", "intermediario", (), "ombro_escapula",
    ),
    "d7a418d4-d0cb-4f85-8a7c-1e9d97152cbd": (
        "mobilidade", "bilateral", "repeticoes", "intermediario", ("polia",), "ombro_escapula",
    ),
    "142fcef5-63a7-4d30-81e4-bc9d7073fe99": (
        "mobilidade", "bilateral", "repeticoes", "iniciante", (), "ombro_escapula",
    ),
    # posterior de coxa
    "1fae7d45-0731-4640-8809-94c76b836571": (
        "mobilidade", "unilateral", "repeticoes", "iniciante", (), "posterior_de_coxa",
    ),
    "821e289e-bd39-4410-b436-6f2a43bc3649": (
        "mobilidade", "bilateral", "repeticoes", "intermediario", ("polia",), "posterior_de_coxa",
    ),
    "b5529305-04a2-4ca2-af6a-4a67d3e4aca4": (
        "mobilidade", "unilateral", "segundos", "iniciante", ("elastico",), "posterior_de_coxa",
    ),
    # substitutos de academia, nível intermediário
    "eb8d3fa8-8cfc-4961-8e3d-5bf0a5081797": (
        "equilibrio", "unilateral", "repeticoes", "intermediario", ("caixa",), None,
    ),
    "591992cb-48ee-4b39-b790-e05b4a2c11e3": (
        "dominante_de_joelho", "unilateral", "repeticoes", "intermediario",
        ("halteres", "banco"), None,
    ),
    "a6bced3c-72f5-42a3-9438-5569d46f49fd": (
        "anti_rotacao", "bilateral", "repeticoes", "intermediario", ("barra", "anilhas"), None,
    ),
    "069711c7-565a-4abb-90a7-614f66dd9dc3": (
        "anti_rotacao", "bilateral", "repeticoes", "intermediario", ("fita_de_suspensao",), None,
    ),
    "768e0703-a04d-4d97-89ce-a49cd6be2b06": (
        "anti_rotacao", "unilateral", "repeticoes", "intermediario", ("kettlebell",), None,
    ),
    "81c6b9ef-7cb7-4328-8cb4-47ae8ecc42be": (
        "core", "unilateral", "repeticoes", "intermediario", (), None,
    ),
    # alternativas que faltavam (seção 3)
    "6b6c69bc-0b1e-4b2f-ab61-4945eb18047e": (
        "puxar_horizontal", "unilateral", "repeticoes", "intermediario", ("polia",), None,
    ),
    "7ae1aca7-cdd4-4a81-b22c-f31778462b6b": (
        "puxar_horizontal", "unilateral", "repeticoes", "intermediario", ("barra", "anilhas"), None,
    ),
}

ENTRADAS_ANTES_DO_T175 = 70

# Os exercícios de carregar saem do catálogo do planejador (decisão do Lucas, 23/11/2026): as duas
# caminhadas e, na volta 2 (decisão do arquiteto, 24/11/2026), o levantar turco.
LEVANTAR_TURCO = "309bfd2b-1af4-49db-b64b-d7d7c7dd39bb"
CAMINHADA_DO_FAZENDEIRO = "3393db0b-98b7-4d53-a0d4-985f97875295"
CAMINHADA_COM_PESO_DE_UM_LADO = "b6c19c36-34be-4d9f-8c07-8bdf9ab3ba1a"

# Os três exercícios que o T-161 deixou sem alternativa de mesma lateralidade.
REMADA_UNILATERAL_COM_HALTERES = "94a5c406-7bcd-47f3-9687-bdf92a763932"
PALLOF_NA_POLIA = "e56f2970-e4c9-45eb-8e8c-52abb590e7a6"
AGACHAMENTO_PROFUNDO_NO_RACK = "f9e06649-21ec-47a0-b73c-0a79f046f1c7"


@pytest.mark.parametrize(("uuid", "esperado"), sorted(ENTRADAS_DO_SPIKE.items()))
def test_spike_entry_is_in_the_catalog_as_the_table_says(
    uuid: str, esperado: EntradaDoSpike
) -> None:
    pattern, laterality, unit, level, equipment, region = esperado
    entrada = next((e for e in load_catalog(CATALOGO).entries if str(e.uuid) == uuid), None)

    assert entrada is not None, f"a UUID {uuid} do spike não está no catálogo"
    assert (
        entrada.pattern.value,
        entrada.laterality.value,
        entrada.unit.value,
        entrada.level.value,
        tuple(sorted(e.value for e in entrada.equipment)),
        entrada.mobility_region.value if entrada.mobility_region else None,
    ) == (pattern, laterality, unit, level, tuple(sorted(equipment)), region)
    assert not entrada.alternating


def test_the_planner_catalog_gained_the_spike_entries_and_lost_only_the_three_carries() -> None:
    # T-187: as três de carregar seguem no arquivo, marcadas `planner: false`; o catálogo do
    # planejador é o resto.
    planejador = [e for e in load_catalog(CATALOGO) if e.planner]

    assert len(planejador) == ENTRADAS_ANTES_DO_T175 - 3 + len(ENTRADAS_DO_SPIKE)


def test_every_mobility_entry_says_the_region_it_works() -> None:
    sem_regiao = [
        e.name
        for e in load_catalog(CATALOGO)
        if e.pattern == MovementPattern.MOBILITY and e.mobility_region is None
    ]

    assert not sem_regiao, f"mobilidade sem a região que trabalha: {sem_regiao}"


@pytest.mark.parametrize("regiao", list(MobilityRegion))
def test_each_preparation_region_has_enough_options_to_rotate(regiao: MobilityRegion) -> None:
    # Cada exercício de preparo entra em no máximo 2 treinos por volta (spec, preparo do dia) e o
    # Lucas treina 5 vezes por semana: cobrir os 5 treinos de uma região exige ao menos 3.
    opcoes = [e.name for e in load_catalog(CATALOGO) if e.mobility_region == regiao]

    assert len(opcoes) >= 3, f"{regiao.value}: só {len(opcoes)} opção(ões): {opcoes}"


def test_carries_are_not_in_the_planner_catalog() -> None:
    catalog = load_catalog(CATALOGO)
    planejador = [e for e in catalog if e.planner]
    uuids = {str(e.uuid) for e in planejador}
    nomes = {e.name for e in planejador}

    assert CAMINHADA_DO_FAZENDEIRO not in uuids
    assert CAMINHADA_COM_PESO_DE_UM_LADO not in uuids
    assert "Caminhada do fazendeiro com dois halteres" not in nomes
    assert "Caminhada unilateral com um halter" not in nomes
    assert LEVANTAR_TURCO not in uuids
    assert not [e for e in planejador if e.pattern == MovementPattern.CARRY]
    assert not catalog.by_pattern(MovementPattern.CARRY)


def test_the_three_exercises_of_t161_have_an_alternative_with_the_same_laterality() -> None:
    # RF-18, escrita à mão: mesmo padrão, mesma unidade, mesma lateralidade e o mesmo valor de
    # «alternado», com outro conjunto de equipamento.
    catalog = load_catalog(CATALOGO)
    for uuid in (REMADA_UNILATERAL_COM_HALTERES, PALLOF_NA_POLIA, AGACHAMENTO_PROFUNDO_NO_RACK):
        principal = catalog.get(uuid)
        candidatas = [
            c.name
            for c in catalog.available(equipment=ACADEMIA_COMPLETA)
            if c.uuid != principal.uuid
            and c.pattern == principal.pattern
            and c.unit == principal.unit
            and c.laterality == principal.laterality
            and c.alternating == principal.alternating
            and set(c.equipment) != set(principal.equipment)
        ]
        assert candidatas, f"«{principal.name}» segue sem alternativa de mesma lateralidade"


def test_the_stability_patterns_have_options_above_the_beginner_level() -> None:
    # O que o Lucas achou fácil na semana 1 (equilíbrio, bird dog): com a regra de nível, o aluno
    # intermediário precisa de opção de nível intermediário nesses padrões e no core.
    catalog = load_catalog(CATALOGO)
    precisam = (MovementPattern.BALANCE, MovementPattern.ANTI_ROTATION, MovementPattern.CORE)

    for pattern in precisam:
        acima = [e.name for e in catalog.by_pattern(pattern) if e.level != Level.BEGINNER]
        assert acima, f"{pattern.value}: nenhuma opção acima do nível iniciante"


# --- T-178: o implemento do peso livre (spec rev. 46, RF-03) ------------------------------------

PESO_LIVRE = frozenset({Equipment.BARBELL, Equipment.DUMBBELLS, Equipment.KETTLEBELL})
"""O equipamento que carrega a carga: barra, halteres e kettlebell. Anilha, banco e rack não."""

# Escrito à mão a partir da spec (§ Catálogo de exercícios): nome → implemento.
IMPLEMENTO_DOS_EXEMPLOS_DA_SPEC: dict[str, Implement] = {
    "Remada unilateral com um halter": Implement.ONE_DUMBBELL,
    "Desenvolvimento sentado com dois halteres": Implement.TWO_DUMBBELLS,
    "Agachamento livre com barra": Implement.BARBELL,
    "Prancha com remada de kettlebell (um braço)": Implement.KETTLEBELL,
}


def _implementos_do_equipamento(equipment: tuple[Equipment, ...]) -> set[Implement]:
    """Os implementos que o equipamento da entrada admite; vazio se não há peso livre."""
    if Equipment.DUMBBELLS in equipment:
        return {Implement.ONE_DUMBBELL, Implement.TWO_DUMBBELLS}
    if Equipment.KETTLEBELL in equipment:
        return {Implement.KETTLEBELL}
    if Equipment.BARBELL in equipment:
        return {Implement.BARBELL}
    return set()


def test_the_implement_vocabulary_is_the_one_in_the_spec() -> None:
    # Guarda: o vocabulário já nasce pelo esqueleto; trava os valores que o app também lê.
    assert {implement.value for implement in Implement} == {
        "barra",
        "1 halter",
        "2 halteres",
        "kettlebell",
    }


# Peso livre sem carga em kg: a barra do rolamento é a roda do exercício, não a carga, e o
# implemento na nota faria o app pedir «kg na barra» (revisão do T-178).
SEM_CARGA_EM_KG = frozenset({"a6bced3c-72f5-42a3-9438-5569d46f49fd"})


def test_every_free_weight_entry_has_an_implement() -> None:
    catalog = load_catalog(CATALOGO)
    sem_implemento = [
        f"«{e.name}» (uuid {e.uuid})"
        for e in catalog.entries
        if PESO_LIVRE & set(e.equipment)
        and e.implement is None
        and str(e.uuid) not in SEM_CARGA_EM_KG
    ]
    assert not sem_implemento, "peso livre sem implemento:\n" + "\n".join(sem_implemento)


def test_an_entry_without_free_weight_has_no_implement() -> None:
    # Máquina, polia e peso do corpo ficam sem implemento (aceite do T-178).
    catalog = load_catalog(CATALOGO)
    com_implemento = [
        f"«{e.name}»" for e in catalog.entries if not PESO_LIVRE & set(e.equipment) and e.implement
    ]
    assert not com_implemento, "implemento em exercício sem peso livre: " + ", ".join(
        com_implemento
    )


def test_the_implement_is_one_the_equipment_allows() -> None:
    catalog = load_catalog(CATALOGO)
    incoerentes = [
        f"«{e.name}»: {e.implement} com {[str(x) for x in e.equipment]}"
        for e in catalog.entries
        if e.implement is not None
        and e.implement not in _implementos_do_equipamento(e.equipment)
    ]
    assert not incoerentes, "\n".join(incoerentes)


def test_the_implement_examples_of_the_spec_are_in_the_catalog() -> None:
    catalog = load_catalog(CATALOGO)
    por_nome = {e.name: e.implement for e in catalog.entries}

    for nome, implemento in IMPLEMENTO_DOS_EXEMPLOS_DA_SPEC.items():
        assert por_nome.get(nome) == implemento, f"«{nome}» devia ter o implemento {implemento}"


def test_a_dumbbell_exercise_name_says_how_many_dumbbells() -> None:
    catalog = load_catalog(CATALOGO)
    erros = []
    for e in catalog.entries:
        if e.implement == Implement.ONE_DUMBBELL and not (
            "um halter" in e.name and "halteres" not in e.name
        ):
            erros.append(f"«{e.name}»: um halter pede «com um halter» no nome")
        if e.implement == Implement.TWO_DUMBBELLS and "dois halteres" not in e.name:
            erros.append(f"«{e.name}»: dois halteres pedem «dois halteres» no nome")
        if e.implement not in (Implement.ONE_DUMBBELL, Implement.TWO_DUMBBELLS) and (
            "halter" in e.name.lower()
        ):
            erros.append(f"«{e.name}»: o nome fala em halter, o implemento é {e.implement}")
    assert not erros, "\n".join(erros)


def test_a_barbell_or_kettlebell_exercise_name_says_the_implement() -> None:
    catalog = load_catalog(CATALOGO)
    erros = []
    for e in catalog.entries:
        if e.implement == Implement.BARBELL and "barra" not in e.name.lower():
            erros.append(f"«{e.name}»: o implemento é a barra e o nome não diz")
        if e.implement == Implement.KETTLEBELL and "kettlebell" not in e.name.lower():
            erros.append(f"«{e.name}»: o implemento é o kettlebell e o nome não diz")
        if e.implement != Implement.KETTLEBELL and "kettlebell" in e.name.lower():
            erros.append(f"«{e.name}»: o nome fala em kettlebell, o implemento é {e.implement}")
    assert not erros, "\n".join(erros)


def test_every_exercise_that_requires_an_alternative_has_one_made_the_same_way() -> None:
    # RF-18, escrita à mão: mesmo padrão, mesma unidade, mesma lateralidade, o mesmo valor de
    # «alternado» e outro conjunto de equipamento, no cenário de academia completa.
    catalog = load_catalog(CATALOGO)
    disponiveis = catalog.available(equipment=ACADEMIA_COMPLETA)
    sem_candidata = [
        principal.name
        for principal in disponiveis
        if requires_alternative(principal)
        and not [
            c
            for c in disponiveis
            if c.uuid != principal.uuid
            and c.pattern == principal.pattern
            and c.unit == principal.unit
            and c.laterality == principal.laterality
            and c.alternating == principal.alternating
            and set(c.equipment) != set(principal.equipment)
        ]
    ]

    assert not sem_candidata, "sem alternativa feita do mesmo jeito: " + ", ".join(sem_candidata)
