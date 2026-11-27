# Resumo de progresso

O que a IA lê do seu histórico de treino no plano em vigor (T-071). Nasceu do
pedido do Lucas de 11/11/2026 — «o modelo tem que receber de entrada uma
ferramenta para consultar meus dados de progresso, ou alguma forma de ele ver
o meu progresso diário» — e é **resumo pronto no contexto**, não ferramenta
chamável: o planejamento é uma chamada só com JSON estrito, e um resumo
calculado em Python é determinístico, testável e controla a privacidade. As
ferramentas do chat da F4 («sessões recentes» e «histórico de um exercício»)
vão reaproveitar estas funções.

## Contrato

```python
from coach.progress import build_progress, to_llm_text

summary = build_progress(
    ActivePlanVersion(plan=plano, wger_routine_id=7, start=inicio),  # o aprovado em vigor
    sessions,          # WorkoutSession do wger (coach.wger.models)
    logs,              # WorkoutLog do wger, já com lados juntados e trocas reatribuídas
    catalog,           # Catalog (coach.catalog)
    today,             # date; o resumo é função pura dela
    wger_exercise_ids={615: uuid_do_agachamento, ...},  # inverso de exercise_ids_by_uuid()
    day_plans={19: plan.days[0], ...},                  # id do dia no wger → DayPlan
    side_balances=balances,        # de pair_side_logs (lados; pode omitir)
    alternative_uses=uses,         # de reattribute_alternative_logs (trocas; pode omitir)
    wellness=wellness,             # de wellness_by_session (check-in/fechamento; pode omitir)
    text_loads=textos,             # de describe_text_loads (carga em texto; pode omitir)
)
texto = to_llm_text(summary)
```

`build_progress` **não faz I/O**: quem busca no wger é o chamador, e as duas
traduções que dependem do wger entram prontas — o mapa id local → UUID e o
mapa dia do wger → `DayPlan` (este sai de
`coach.progress.service.day_plan_by_wger_id`, pela posição na sequência: o
k-ésimo dia de treino da rotina, na ordem, sem os dias de descanso, é o
k-ésimo treino do plano — Treino A, B, C, …; vale para a rotina nova, só com
os dias de treino, e para o mesociclo atual, de segunda a sexta com sábado e
domingo de descanso; o `start` da rotina nem entra mais (T-180)). `coach progresso mostrar` (CLI) monta tudo isso via
`active_progress_text(wger, store, catalog)` e imprime o texto exato. É o
serviço que junta os lados e reatribui as trocas (T-123): as séries lidas do
wger passam, nesta ordem, por
`reattribute_alternative_logs(logs, entry_exercise_map(structure))` e por
`pair_side_logs(logs, entry_sides(structure))` — os mapas vêm da estrutura da
rotina que ele já leu — e só então montam o resumo; os balanços de lado e os
usos de alternativa que sobram do pipeline entram no `build_progress`.

O mesmo serviço lê o check-in e o fechamento (T-125): `read_wellness` traz
as medições do contrato (SPEC-005), `wellness_by_session` amarra cada uma à
sessão do mesmo dia local e da mesma rotina (fuso do projeto) e o mapa entra
no `build_progress`; se a leitura das medições falhar, o resumo sai sem essas
linhas, a falha vai para o log e a geração do plano não para. As cargas em
texto das séries que o serviço já lia entram pelo `describe_text_loads`.

## A volta do mesociclo e as séries esperadas

Uma regra só decide a volta: `session_turns` (em `build.py`) olha a ordem
das sessões da rotina — a ordem da sequência é a `position` do treino que o
mapa `day_plans` liga a cada dia do wger (T-171). O treino antigo solto, só
com o dia da semana, fica na posição do dia (segunda 1, … domingo 7), que
conserva a ordem dos dias. Começa volta nova quando o treino feito
vem antes do último feito na ordem, ou é o mesmo (spec › «Estrutura do
mesociclo», revisão 45): o treino depois do último da sequência abre a
volta seguinte, e o mesmo treino feito de novo também fecha uma volta e
abre outra. Perder um dia não perde o treino, só o adia — a sexta atrasada
continua na volta dela. Treino em dia fora da sequência fica na volta
corrente, sem mudar a ordem. A iteração gravada no log não decide a volta:
ela sai dos dias feitos, na ordem em que foram feitos.

Sobre a volta, `turn_and_expected_sets(turn, prescriptions,
progression_turns)` diz as séries esperadas: cheias nas voltas de
progressão e metade, arredondada para cima, na recalibração — que é a
**última volta** do mesociclo, a que passa das `progression_turns` primeiras
(o campo `progression_weeks` do plano conta voltas desde a revisão 45 da
spec). O serviço, o balanço por exercício e o texto usam as duas funções;
a adesão é por volta: treinos feitos na volta sobre os treinos da
sequência (`len(plan.days)`), contados só os treinos da sequência —
sessão em dia fora dela (descanso, dia órfão) tem volta para a linha
do treino, mas não é treino feito da volta, e a adesão nunca passa de
feitos > planejados (T-180). A volta em andamento — a última, ainda
incompleta — aparece como «em andamento», não como falta.

O calendário não decide nada aqui: o cabeçalho do texto mostra quantos
dias de calendário o plano já tem só como informação. O relatório semanal
da F4 continua por semana do calendário.

## O que o resumo traz

- **o período**: início do plano (data de início da aprovação), `today`, a
  volta decorrida (a do último treino feito) e os dias de calendário do
  plano, só como informação;
- **adesão por volta**: treinos feitos na volta contra os treinos da
  sequência (`len(plan.days)` por volta), contados só os treinos da
  sequência (T-180); a volta em andamento vem
  «em andamento», não como falta;
- **uma linha por treino**: data, volta (pela ordem das sessões), dia do
  plano, exercícios feitos contra planejados, versão estimada (a maior
  versão cujos exercícios todos tiveram ao menos uma série), a `impression`
  da sessão e a anotação dela em `notes` —
  o feedback que a pessoa escreveu ao fechar o treino (T-094), normalizado
  numa linha só: quebras de linha e sequências de espaços viram um espaço.
  O check-in e o fechamento da sessão (T-125), quando respondidos, viram as
  duas linhas dela no texto (abaixo).
  A conta segue a mesma regra
  da versão do treino (abaixo): o «feitos contra planejados» conta só o
  escopo da versão treinada — sem versão estimada, o dia inteiro — e o
  exercício de fora da versão que teve série não some: a linha diz
  «+1 além da versão»;
- **por exercício do plano** (UUID do catálogo e nome): treinos em que teve
  série, séries feitas contra planejadas (metade na volta de
  recalibração, que é a última), vezes no topo da faixa em todas as séries
  no RIR alvo, vezes abaixo do piso (média da sessão sob o piso), RIR médio
  contra o alvo, 1RM estimado no primeiro e no último treino com tendência
  (`subindo`/`estavel`/`caindo`/`sem_dado`) e a marca **estagnado** (duas ou
  mais sessões seguidas abaixo do piso — spec › «Limites que a IA não fura»).
  Com séries de lado ou trocas, a linha do exercício ganha as linhas novas
  abaixo (o texto da IA as descreve). A mesma UUID pode ter prescrições
  diferentes em dias diferentes: a primeira
  define os campos descritivos (unidade, RIR alvo), mas **cada treino é
  avaliado pela prescrição do próprio dia** — e o exercício prescrito e
  pulado conserva o denominador (0 feitas contra as planejadas daquele dia);
- **a versão do treino define o que estava planejado nele** (decisão do
  arquiteto de 12/11/2026): cada sessão tem uma versão treinada — a maior
  versão cujos exercícios todos tiveram ao menos uma série — e escolher a
  versão curta não é falha. Exercício de fora da versão treinada não era
  planejado naquele treino: não é treino, nem pulado, nem denominador (as
  séries que houver contam como trabalho extra, sem o alvo do dia).
  Exercício de dentro da versão, sem série, é pulado: conta no denominador,
  aparece como pulado no texto, mas não conta como treino feito e nunca é
  extremo do 1RM. Sessão sem versão estimada não encurtou nada: vale o dia
  inteiro como planejado;
- **fora do plano**: exercícios registrados que não estão no plano, com a
  contagem de séries;
- **órfãos**: logs sem `routine`/`slot_entry` não entram e são contados em
  `ignored_orphan_logs`.

## 1RM estimado

Fórmula de **Epley** com repetições efetivas = repetições feitas + RIR:
`1RM = carga × (1 + (reps + RIR) / 30)` (spec › «Limites que a IA não fura»:
«usa repetições feitas + repetições na reserva»). Valem o primeiro e o
**último treino com série** do exercício: treino sem série (pulado ou de fora
da versão treinada) nunca é extremo. Se um dos extremos tem série, mas nenhuma
elegível, o campo fica ausente e a tendência, `sem_dado` — nada de emprestar
o valor de um treino do meio. Por sessão vale o melhor conjunto. Ficam de fora
as séries com mais de 4 na reserva, sem RIR relatado, e os logs que não estão
em kg e repetições. Exercícios em **segundos** (isometria e mobilidade) ficam
`sem_dado` de 1RM e contam só séries e o tempo total.

## O texto da IA

`to_llm_text` gera um texto compacto em PT-BR com teto de **12 mil
caracteres** (≈ 3 mil tokens) — teto **garantido**: o último degrau de
compactação confere o tamanho e, se ainda passar, corta no teto com a marca
explícita «(resumo cortado)». Passou do teto, a compactação desce em degraus,
na ordem: as linhas de treino mais antigas viram um agregado por volta
(`Volta 3: 5 treinos` — sem datas, porque a volta não tem janela fixa no
calendário), uma a uma; o balanço por exercício muda para um formato compacto
(com legenda) e a linha de adesão guarda só as últimas 8 voltas mais o total
(`últimas 8 de 52; total 340/357`, contado só nas voltas fechadas — a em
andamento não entra); por último, os nomes de exercício truncam. **O balanço
nunca perde exercício** — cada um continua com a sua linha, só o formato
muda. Os números concordam com o substantivo: «1 treino, 1/1 série», «2
treinos, 2/2 séries». Sem treinos, a frase única: «Sem histórico de treino
neste plano.».

O texto diz «volta» onde dizia «semana» (T-170): o cabeçalho traz a volta
decorrida e os dias de calendário do plano, só como informação, e a volta em
andamento aparece como «em andamento», não como falta.

O treino com anotação ganha logo abaixo a linha `  Feedback do aluno:
«anotação»` — o campo «Feedback para o seu Personal de IA» do app, que existe
para a IA ler (T-094). Anotação maior que `NOTE_MAX` (1.000 caracteres) sai
cortada: os 999 primeiros + «…». A volta dobrada em agregado perde as linhas
dos treinos dela e, com elas, o feedback — o das voltas mais novas é o que
fica. Sem anotação, não há linha nenhuma: um resumo em que nenhuma sessão tem
anotação sai igual ao de antes, caractere por caractere.

O treino com check-in ou fechamento (T-125) ganha as linhas deles logo abaixo
da linha do treino, **antes** do feedback, com dois espaços de recuo — são as
linhas que `wellness_lines` escreve, sem mudança:

- `  Check-in: sono 4/5, energia 3/5, dor 2/10 (ombro, direito)`
- `  Fechamento: esforço 7/10, sem dor`

A ordem é esta: check-in, fechamento, feedback. As duas linhas são do treino:
a volta dobrada em agregado as perde junto com a linha do treino dela, como
já acontece com o feedback. Sem medição de um momento, a linha dele não sai —
um resumo sem medição nenhuma e sem carga em texto sai igual ao de antes,
caractere por caractere.

Duas linhas novas (T-123) saem no balanço por exercício, logo abaixo da linha
do exercício dela, com dois espaços de recuo:

- **lados** (RF-06), no exercício com `SideBalance`:
  `  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)`
  — a medida é `kg×rep` quando todas as séries dos dois lados têm peso em
  quilo e repetições em repetições (`  Lados: esquerda 160,0 · direita
  200,0 kg×rep por série (esquerda 20% abaixo)`), `s` quando as séries são
  em segundos (T-153; a média é o tempo, sem o peso: `  Lados: esquerda 20,0
  · direita 30,0 s por série (esquerda 33% abaixo)`) e `rep` caso contrário.
  Exercício que mistura unidades das repetições (uma série em repetições,
  outra em segundos, por troca livre) não tem média em comum: a linha diz
  só `  Lados: unidades diferentes entre as séries (sem comparação)`, sem
  médias nem lado mais fraco, e o número de séries sem par, se houver, a
  fecha como nas outras; com
  as duas médias presentes e iguais, o parêntese fecha em `(iguais)`; com
  série sem par, o número delas fecha a linha (`… (esquerda 20% abaixo); 1
  série sem par`). Os números vêm como o módulo dos lados os entrega: as
  **médias com uma casa decimal** e o **percentual calculado dessas médias
  já arredondadas** — quem lê 7,0 e 8,0 refaz a conta e chega aos 13% que
  aparecem. No caso de só um lado ter série, o lado sem série sai «—» e o
  parêntese diz `(sem comparação)` — igualdade é uma medida, e aqui não
  houve (`  Lados: esquerda 10,0 · direita — rep por série (sem
  comparação); 2 séries sem par`, com o «—» na esquerda quando é a direita
  que treinou); sem média nenhuma dos dois lados, a linha de lados não sai;
- **alternativa** (RF-18), no exercício do plano que foi feito com outra:
  `  Feito com alternativa: Agachamento taça com halter (2 treinos)`. O nome
  é o do catálogo; exercício fora do catálogo sai `outro exercício`. Duas
  alternativas diferentes dividem a linha, separadas por `; `; a conta entre
  parênteses é a de **treinos** em que a alternativa foi usada — as duas
  entradas de lado de um mesmo treino contam um treino só.

As duas linhas são do balanço: seguem a regra dele na escada de compactação
— não são cortadas antes das linhas de treino das voltas antigas — e saem
junto com a linha do exercício delas, em qualquer degrau; nunca fica uma
linha de lado sem o exercício em cima. Sem entrada de lado e sem exercício
trocado, nenhuma das duas aparece e o texto sai igual ao de antes.

Uma terceira linha do balanço (T-125): **carga em texto** (RF-20), no
exercício que tem série com carga em texto — `  Carga em texto: «elástico
verde» → «elástico azul»`, a frase de `describe_text_loads` com a inicial
maiúscula. Ela segue a regra do balanço: sai junto com a linha do exercício
em qualquer degrau da compactação.

Privacidade (spec › «Privacidade»): o texto não leva nome, e-mail, usuário,
id de rotina nem id de sessão. A anotação da sessão vai como está escrita — é
para a IA que ela serve — e a pessoa não deve escrever ali nome, contato ou
outro dado que identifique alguém; `docs/PRIVACIDADE.md` traz a observação
para quem usar o sistema com outras pessoas. Datas de treino podem ir.

## Carga em texto

A carga de uma série pode ser um texto curto (RF-20): a opção «texto» no
menu de unidades do app guarda o que a pessoa escreveu — «elástico verde»,
«polia no furo 7» — no campo `weight_text` do log; nessas séries o `weight`
é nulo. `coach.progress.loads.describe_text_loads(logs)` condensa essa
história numa frase por exercício, com o id do exercício no wger como chave:

```python
from coach.progress.loads import describe_text_loads

describe_text_loads(logs)
# {615: "carga em texto: «elástico verde» → «elástico azul»"}
```

Sessões seguidas com o mesmo texto contam uma vez; mais de três textos na
história ficam os três últimos, com «… → » na frente. O texto vai como a
pessoa escreveu, entre aspas angulares, numa linha só e cortado em 60
caracteres. Função pura — nada de I/O, nada de relógio. A entrada da frase
no resumo que a IA lê é deste ticket (T-125): o serviço passa o mapa ao
`build_progress` e a frase vira a linha `  Carga em texto: …` do balanço do
exercício. O mapa vem das séries lidas, antes de os lados se juntarem: a
anotação de qualquer lado entra, ainda que a série fique sem par. A frase
é por exercício e sessão, sem olhar a entrada: num
exercício de duas entradas (lados) com textos diferentes na mesma sessão,
vale o último texto da sessão para os dois — limitação conhecida (decisão do
arquiteto de 18/11/2026), e a linha do resumo não afirma carga por lado.

## Séries por lado

O unilateral dos blocos de força e de unilateral e estabilidade é gravado
como duas entradas no mesmo slot, uma por lado (SPEC-004, versão 2 das
notas), e cada lado gera a sua série — o dobro de séries no wger, cujas
estatísticas nativas contam em dobro. A spec conta série feita nos dois
lados como **uma**, e o RF-06 pede a diferença entre os lados.
`coach.progress.sides` junta os lados, como função pura:

```python
from coach.progress.sides import entry_sides, pair_side_logs

sides = entry_sides(wger.get_routine_structure(routine_id))  # entradas com lado
logs, balances = pair_side_logs(logs, sides)
```

`entry_sides` lê o comentário de cada entrada com `parse_entry_comment`:
entrada sem lado, «cada lado» ou «alternado» fica fora do mapa. No
pareamento, dentro de uma sessão e de um par (o slot com o exercício), a
1ª série da esquerda junta com a 1ª da direita, a 2ª com a 2ª, pela ordem
de `date`: a série juntada leva o menor `repetitions`, `weight` e `rir` —
sem o valor num lado, nenhum —, a `date` mais tardia e o `slot_entry` da
entrada da esquerda, porque é o lado fraco que diz se o alvo foi cumprido
(spec › «Simetria»). Série sem par não sai na lista e conta em `unpaired`.
Cada exercício com série de lado ganha um `SideBalance`: a diferença entre
as médias por série, medida em `kg_x_rep` quando todas as séries dos dois
lados têm peso em quilo e repetições em repetições, em `s` quando elas são
em segundos, em `mixed_units` (sem médias nem lado mais fraco) quando o
exercício mistura unidades das repetições, senão em `rep`, com o
lado mais fraco e o percentual arredondado ao inteiro mais próximo;
`sessions` conta as sessões em que o exercício teve série dos dois lados,
ainda que em slots distintos.

A entrada disso no resumo que a IA lê é a deste ticket (T-123): o serviço
pareia as séries antes de montar o resumo — três séries por lado contam
**três** feitas, série sem par não conta — e o `SideBalance` de cada
exercício entra no balanço dele como a linha `  Lados: …` descrita acima.

## Alternativas

A série feita com o exercício alternativo (RF-18) é gravada no wger com o
exercício do alternativo e o `slot_entry` da entrada original;
`coach.progress.alternatives` devolve essas séries ao exercício do plano:
`entry_exercise_map` tira da estrutura o mapa entrada → exercício planejado
e `reattribute_alternative_logs` reatribui as séries trocadas, com o
registro de cada troca (`AlternativeUse`). O serviço chama os dois antes do
pareamento dos lados — uma troca pode ser num exercício de lado — e o
resumo conta a série trocada como o exercício do plano feito: ela entra nos
«exercícios feitos contra planejados» do treino e no balanço do exercício
do plano, sem passar por «fora do plano». Os usos entram na linha
`  Feito com alternativa: …` descrita acima, com o nome do catálogo —
exercício fora do catálogo sai `outro exercício` — e a conta de treinos em
que cada alternativa foi usada.

## Testes

```bash
uv run pytest -q tests/progress
```

Sem rede e sem banco: sessões e logs nascem das fábricas do `conftest` sobre
o catálogo mini; o serviço e o CLI usam as fixtures reais do wger
(`tests/fixtures/wger/`) com um cliente falso na fronteira, e
`test_wger_integration.py` roda o `WgerClient` de verdade sobre um endpoint
falso que filtra como o servidor.
