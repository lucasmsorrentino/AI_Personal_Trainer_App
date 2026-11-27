# Medição da duração real dos treinos

Quanto cada treino, bloco e intervalo **levou de verdade**, contra o que a
estimativa previa (T-172). Nasceu da calibração que o Lucas pediu em
23/11/2026 — os treinos da semana 1 levaram 75–82 min contra ~50 previstos,
e o preparo 18–30 min contra 10 — e alimentou a calibração da estimativa
(T-173): as constantes medidas em 24/11/2026 (preparo de 280 s por exercício
de preparo da versão e 60 s por série fora do preparo) estão na estimativa e no previsto daqui.

## Contrato

```python
from coach.duration import build_duration_report, duration_text

report = build_duration_report(
    sessions,          # WorkoutSession do wger (coach.wger.models)
    logs,              # WorkoutLog, já com lados juntados e trocas reatribuídas
    day_plans={19: plan.days[0], ...},                  # id do dia no wger → DayPlan
    wger_exercise_ids={615: uuid_do_agachamento, ...},  # inverso de exercise_ids_by_uuid()
    limits=None,       # PlanLimits; padrão os do motor (preparo 280 s/exercício, 4 s/rep, 60 s/série, transição 60)
)
texto = duration_text(report)
```

`build_duration_report` **não faz I/O**: quem busca no wger é o chamador.
`coach duracao medir` (CLI) monta tudo isso via
`measured_duration_text(wger, store)` e imprime o texto exato — o mesmo
pipeline de leitura do `coach progresso mostrar` (estrutura,
sessões, séries, reatribuição de alternativas e junção de lados, T-123),
com as séries esperadas por sessão calculadas **pela volta dela**
(:func:`coach.progress.build.session_turns`, T-170: a ordem das sessões
da rotina, nunca o calendário), para o cliente não reler sessão por
sessão. É leitura somente: nenhum método de escrita é chamado.

## O que se mede

- **Duração real do treino**: do início ao fim da sessão. A estimada é a
  da **versão feita** — a maior versão cujos exercícios todos tiveram ao
  menos um check, a mesma regra do resumo de progresso.
- **Duração real por bloco** (preparo, força, unilateral e estabilidade,
  prevenção): do primeiro check do bloco à fronteira dele — o primeiro check
  de outro bloco que vem **depois, no relógio**, do primeiro check dele
  (T-173: bloco feito fora de ordem não ganha fronteira no passado e nunca
  sai negativo). O último bloco no relógio dura até o fim da sessão; bloco
  sem check não tem duração real («sem check» no texto).
- **Mediana do intervalo entre séries**: checks seguidos do mesmo
  exercício, contra o previsto para a série — trabalho (teto da faixa ×
  segundos por repetição, dobrado no unilateral) + descanso + o termo por
  série de `PlanLimits` (60 s, a mesma leitura da estimativa).
- **Mediana da transição**: do último check de um exercício ao primeiro do
  seguinte, contra a transição prevista + a primeira série do exercício que
  entra (trabalho e termo por série; o check marca o fim da série).

A estimativa contra a qual a real é medida usa os limites padrão de
`PlanLimits` — os números com que o planejador mediu o plano em vigor
quando o perfil não os sobrescreve. A calibração veio no T-173 (constantes
medidas em 24/11/2026); ler as sobrescritas do perfil da versão, se a
calibração pedir, é outro ticket.

## Quem fica de fora, e por quê

- **Sessão sem fim**: o modelo do wger exige início, então só o fim pode
  faltar; sem ele não há duração real e a sessão fica de fora de tudo,
  contada no texto («N sessões sem fim»).
- **Sessão sem exercício do plano com duas séries**: sem dois checks não
  há intervalo entre séries; a sessão fica de fora **dessa** mediana e é
  contada. A transição não pede duas séries e segue valendo.
- **Série de exercício fora do dia do plano**: sem previsto contra o qual
  medir, não gera amostra (nem de série, nem de transição quando é ela que
  entra).

Séries órfãs (sem vínculo com rotina/entrada) contam como check do mesmo
jeito: o horário é real. Exercício unilateral tem um check por série
completa — os lados se juntam antes, na hora do lado mais tardio.

## Privacidade

O texto só tem tempos e contagens (datas de treino e blocos): nada de nome
da pessoa, e-mail ou id — nem de rotina, sessão ou exercício do wger. O
comando roda no terminal do operador, mas segue a mesma regra do texto que
a IA lê.
