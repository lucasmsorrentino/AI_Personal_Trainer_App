# Prompts

Prompts do Coach, em PT-BR, versionados pelo sufixo do nome do arquivo:
`planner_v1.md`, `planner_v2.md`…

**Versão publicada nunca se edita.** O prompt usado fica registrado em cada
`plan_version` do banco; editar um arquivo já publicado quebraria a auditoria de
qual prompt produziu qual plano. Toda mudança — texto, regra, exemplo — vira um
arquivo novo com o sufixo incrementado (`planner_v2.md`).

O código lê e renderiza pelo módulo `coach/prompts.py`:

- `load(nome, versão)` lê `prompts/{nome}_{versão}.md`; versão inexistente é
  `FileNotFoundError`, sem fallback.
- `render(template, **valores)` usa `string.Template.substitute`: placeholder sem
  valor é `KeyError` e valor sem placeholder é `ValueError` — nada de substituição
  silenciosa. Cifrão literal no texto do prompt se escreve `$$`.
- `version_of("planner_v1")` devolve `"v1"`; é a versão que acompanha o
  `plan_version` na hora de gravar o plano.
- `example_plan_text()` devolve o JSON do plano de exemplo, sempre de
  `coach/domain/examples/valid_3x_full_body.json`: o exemplo mora num lugar só,
  e é ele que preenche o `$plano_exemplo` em produção e em teste.

O `planner_v1.md`, o `planner_v2.md` e o `planner_v3.md` esperam os mesmos quatro
placeholders: `$perfil`, `$catalogo`, `$plano_exemplo` e `$erros_anteriores` (string
vazia na primeira tentativa). O `v2` (T-050) acrescenta a regra das restrições que só
avisam: com `bloqueia: false`, a região não é proibida — o plano pode usar os
exercícios que a carregam com execução cuidadosa, toda semana inclui prevenção para a
região e a `rationale` explica o que foi feito por ela.

O `v3` (T-053) acrescenta ao `v2`:

- **as três versões de cada treino** (RF-17): cada exercício traz `version`
  (`curta` até 25 min, `media` até 40 min, `completa` até os minutos do perfil), em
  ordem de prioridade dentro do bloco, de modo que a curta é um começo da completa;
- **alternativas para máquina ocupada** (RF-18): `alternatives` do mesmo padrão e com
  outro equipamento, obrigatórias para exercício com barra, polia, rack ou banco;
- **as correções apontadas pela medida do T-027**: o padrão de cada exercício é o do
  catálogo (nunca trocado, mesmo para equilibrar joelho × quadril), o bloco de força é
  sempre em repetições (3 a 6, nunca segundos) e a versão completa cabe nos minutos do
  perfil;
- **o uso dos textos livres do perfil** (RF-19): a `filosofia` vale sempre e a
  `prioridade_atual` pesa na escolha e no volume, dentro das regras — nenhum dos dois
  passa por cima do validador ou das restrições, e perfil sem os dois continua
  planejável. Com isso o `v3` retira a seção «Prioridades» fixa do `v2`: desde a
  revisão 36 da spec, filosofia e prioridade vêm do perfil, não do prompt.

O `v4` (T-065) acrescenta ao `v3` o que a medida do T-053 apontou como as duas
violações dominantes:

- **a alternativa tem a mesma unidade do principal** (RF-18): no catálogo,
  `repeticoes` com `repeticoes` e `segundos` com `segundos`, porque a prescrição é
  compartilhada. Sem candidata com o mesmo padrão, outro equipamento, equipamento do
  perfil e a mesma unidade, o exercício fica sem alternativa — e um principal com
  barra, polia, rack ou banco sem alternativa possível não se escolhe;
- **a conta da duração ensinada ao modelo** (RF-17; SPEC-002, R16): preparo fixo de
  10 min; por exercício fora do preparo, cada série vale
  `trabalho × fator_lateralidade + descanso` — o trabalho é o topo da faixa × 4 s
  por repetição (ou o topo em segundos) e o fator 2 vale só no unilateral, nunca no
  descanso — e cada exercício ainda soma `+ 60 s` de transição; superset não
  desconta. O modelo confere, antes de responder, que a versão completa cabe nos
  minutos do perfil.

O `conhecimento_treino_v1.md` (T-070) é a base de conhecimento de treino: explica o
porquê de cada regra do motor de treinamento (`docs/spec.md` § Motor de treinamento),
com a força da evidência e as fontes conferidas, e traz a seção «Como ler o seu
progresso» para o replanejamento. Não é um prompt com ordens nem cria regra: vai
inteiro em todo planejamento, como contexto (até 8.500 tokens, contados por
`len(texto) / 4`), e quem o liga ao prompt é o T-073 (`planner_v5`). É versionado como os prompts:
mudar o conteúdo — uma regra, uma fonte, uma frase — pede um arquivo novo
(`conhecimento_treino_v2.md`), nunca a edição do publicado. O texto não tem cifrão,
para não ser lido como placeholder se passar pelo `render`.

O `planner_v5.md` (T-073) parte do `v4` e lê a base de conhecimento e o progresso:

- **dois placeholders novos**: `$conhecimento` recebe o `conhecimento_treino_v1.md` inteiro,
  carregado por `coach.prompts.load`, e `$progresso` recebe o `to_llm_text` do resumo de
  progresso (T-071) ou a frase «Sem histórico de treino neste plano.». Sem o progresso, o
  `plan` passa a frase de sem histórico; quando a leitura do wger falha, o `coach plano gerar`
  passa «Progresso indisponível nesta geração.»;
- **a seção «Seu progresso no plano em vigor»** diz o que fazer com o progresso (exercício
  `estagnado` troca de variação no mesmo padrão; sessão sempre feita na versão curta põe o
  essencial na curta daquele dia), manda a `rationale` explicar o que mudou por causa dele e
  diz que **o progresso nunca passa por cima** das regras, das restrições nem da segurança;
- **o limite da `rationale`**: o `$limite_rationale` recebe `RATIONALE_MAX_LENGTH`
  (`coach/domain/plan.py`), sem número escrito à mão no arquivo, e o prompt pede uma frase
  completa no fim (no plano real de 11/11/2026 a justificativa saiu cortada no meio da
  palavra, nos 1500 caracteres);
- **as três correções do plano real de 11/11/2026**: a regra da perna pesada do T-075 entre as
  regras do validador; o exercício limitado pela pegada (o agachamento taça) fora da faixa de
  3–6 repetições do bloco de força; e o exercício só com o peso do corpo no bloco unilateral,
  que leva carga quando o catálogo tem a variação com halter ou kettlebell;
- **o bloco de força só tem os quatro padrões de força**: na sessão-modelo, o item `forca` diz que
  os básicos são só de dominante de joelho, dominante de quadril, empurrar e puxar; panturrilha e
  tibial, core, glúteo médio, manguito, equilíbrio e mobilidade vão no `prevencao` ou no `preparo`.
  A frase entrou no próprio `v5`, que ainda não tinha sido usado em produção; a medida do T-073 é do
  `v5` antes dela.

O `v5` usa o `conhecimento_treino_v1`. **Mudar o conhecimento pede um `v7`**: a `plan_version`
registra só a versão do prompt, e é ela que diz qual conhecimento o plano leu.
O `v4` segue intacto e não tem `$conhecimento` nem `$progresso`.

O `planner_v6.md` (T-083) parte do `v5`, com os mesmos placeholders **menos `$erros_anteriores`**
(segue com `$conhecimento` e o `conhecimento_treino_v1`). O que muda em relação ao `v5`:

- **a nova tentativa corrige o plano anterior:** a seção «Erros da tentativa anterior» sai e entra
  «Quando o plano volta com erros»: o LLM recebe de volta o plano que escreveu e a lista do que
  consertar, e devolve o mesmo plano, completo, mudando só o que foi apontado. Quem monta as
  mensagens é o `coach.planner.planner` (veja o `coach/planner/README.md`);
- **a tabela de custo típico** na seção da duração, com seis prescrições e os minutos de cada uma
  (conferidos por teste contra `duration.exercise_seconds`), e o parágrafo de **orçamento**, com um
  exemplo de sessão de 50 minutos que cabe;
- **alternativas:** no bloco `preparo`, `alternatives` fica sempre vazia; fora de barra, polia, rack
  e banco, a alternativa é opcional e, na dúvida, fica vazia;
- **a seção «Conferência antes de responder»**, com os números a conferir por sessão e por semana.

O `v6` foi o padrão do T-088 ao T-171 (medida de 13/11/2026: 9 de 10 planos válidos com 50
minutos, em `evals/resultados/2026-11-13_T-088_medida.md`); o `v8` foi o padrão do T-171 ao
T-173, o `v9` do T-173 ao T-189 e desde o T-189 `PROMPT_VERSION` = `v10`.

O `planner_v7.md` (T-096) parte do `v6` com os mesmos placeholders e muda só a seção
«Seu progresso no plano em vigor»: o parágrafo que descreve o resumo passa a citar o
feedback que a pessoa escreveu ao fechar cada sessão (a linha «Feedback do aluno» que o
T-094 pôs no resumo), e a lista de orientações ganha o item **Feedback do aluno** — leve
em conta equipamento que faltou, exercício fácil ou difícil demais, dor ou desconforto e
preferências; o feedback é informação, não ordem: não passa por cima das regras do
validador, das restrições do perfil nem da segurança. O `v7` não chegou a ser o padrão; se
pede com `prompt_version="v7"`.

O padrão foi o `v5` do T-073 ao T-088 (decisão do arquiteto na medida do T-073): o `v5` sem progresso
empatou com o `v4` em planos válidos ao fim das 3 tentativas (8 em 10), o `v5` com progresso fictício
ficou em 6 em 10 (diferença que 10 planejamentos não firmam), e o `v4` tinha o agachamento taça no
bloco de força em 7 dos 8 planos válidos e a `rationale` cortada em 7 dos 8. O `v5` segue no
repositório e se escolhe com `prompt_version="v5"` (no avaliador, `--versao v5`).

O `planner_v8.md` (T-171) parte do `v7`, com os mesmos placeholders, e troca o dia da semana
pela **sequência de treinos** (spec, revisão 45):

- **o plano é uma sequência** (Treino A, B, …): cada treino traz `position` (1, 2, …) no lugar de
  `weekday`, sem repetir nem pular; o próximo é o seguinte ao último feito, no dia em que a pessoa
  puder treinar, e depois do último vem o primeiro, numa **volta** nova. Dia de descanso não entra;
- **a volta substitui a semana** como unidade de progressão: `progression_weeks` conta voltas, e
  as regras de equilíbrio e a conferência são por volta;
- **perna pesada em treinos seguidos** é proibida, contando o último e o primeiro como seguidos
  (com três treinos, a perna pesada fica num só);
- **`treinos_por_semana`** do perfil (no lugar da lista de dias) só estima o calendário.

O `v8` recebe a base **`conhecimento_treino_v2.md`** (T-171), que parte da `v1` com a mesma troca:
a seção 1 explica a sequência e a volta, a sessão-modelo fala em treinos por semana esperados, e
a regra do padrão pesado passa a olhar treinos seguidos, não dias de calendário. A `v2` segue no
teto de 8.500 tokens (`len(texto) / 4`) e sem cifrão. Quem escolhe a base é o
`coach.planner.planner` (`KNOWLEDGE_VERSION_BY_PROMPT`): o `v8` lê a `v2`; os anteriores, a `v1`.

**O `v8` foi o padrão** (`PROMPT_VERSION`) do T-171 ao T-173, por decisão do arquiteto de 23/11/2026: o plano novo
tem de sair em sequência; a medida com o modelo real fica com o T-136. As versões anteriores
ficam e se pedem com `prompt_version`. Desde o T-171 o schema que viaja na chamada é o da sequência para todas as
versões: os prompts anteriores ao `v8` ainda falam de dia da semana no texto, mas o modo estrito
pede `position`.

O `planner_v9.md` (T-173) parte do `v8`, com os mesmos placeholders, e troca a conta da
duração pela calibrada com a duração real dos treinos (medida de 24/11/2026):

- **as constantes medidas:** preparo de **280 s por exercício** de preparo da versão e **60 s por série** fora do
  preparo além do trabalho e do descanso — arrumar a carga, marcar a série, descanso que
  passa; `seconds_per_rep` segue 4 s e `transition_seconds` segue 60 s;
- **o superset economiza o descanso:** os dois exercícios da rodada somam o trabalho e a
  rodada tem um descanso só, o do segundo — cada exercício da rodada soma os 60 s por série
  e a própria transição;
- **pares de antagonistas (empurrar com puxar) em superset são a forma preferida de caber
  no teto**, com as fontes (Robbins et al. 2010; Iversen et al. 2021), na conta e no
  orçamento;
- a **tabela de custo típico** e o **orçamento** recalculados com as constantes medidas
  (exemplo de sessão de 60 min), e a sessão-modelo do preparo diz «2 a 3 exercícios; 280 s
  por exercício na estimativa».

O `v9` recebe a base **`conhecimento_treino_v3.md`** (T-173), que parte da `v2` com a regra
«Encurtar a sessão»: pares de antagonistas em superset como forma preferida de caber no
teto, com o porquê e as fontes (Robbins et al. 2010 [41]; Iversen et al. 2021 [42]),
acrescentadas à lista de fontes. A `v3` segue no teto de 8.500 tokens (`len(texto) / 4`) e
sem cifrão. Quem escolhe a base é o `coach.planner.planner`
(`KNOWLEDGE_VERSION_BY_PROMPT`): o `v9` lê a `v3`; o `v8`, a `v2`; os anteriores, a `v1`.
O `v9` foi o padrão do T-173 (decisão do arquiteto de 24/11/2026, junto com o exemplo no
teto de 60 min) ao T-189.

O `planner_v10.md` (T-189) parte do `v9`, com os mesmos placeholders, e acrescenta a seção
«Ênfase do corpo»: o perfil traz `enfase` — `pernas`, `equilibrado` (o padrão, que vale
também sem o campo) ou `tronco` — e o prompt explica o que fazer com ela. Com `pernas`:
o volume a mais vai no bloco `unilateral_estabilidade`, porque perna pesada no bloco
`forca` não pode cair em treinos seguidos; o treino sem perna no bloco `forca` pode ter
um básico de tronco só; e o mesmo básico de tronco não se repete em dois treinos da
volta. Com `tronco`, o espelho. A rede de segurança é o validador: `regra.enfase`, com o
mínimo de `min_emphasis_ratio` (padrão 1,2) e a conta na mensagem.

O `v10` lê a base **`conhecimento_treino_v3.md`**, a mesma do `v9` — a ênfase é regra do
prompt e do validador, não da base. **O `v10` é o padrão** (`PROMPT_VERSION`) desde o
T-189 (pedido do Lucas de 25/11/2026: priorizar as pernas e transformar a preferência
em pergunta do formulário de perfil).

O T-176 muda o `v9` e a `v3` no próprio arquivo, porque nenhum dos dois rodou em produção:
o planejador passa a ver o `level` e a `mobility_region` de cada exercício no `$catalogo`; o `v9`
explica o preparo do dia (RAMP, Jeffreys 2007: de 2 a 3 exercícios, da região que a força do treino
carrega, o mesmo exercício em no máximo 2 treinos da volta e as quatro regiões na volta) e a regra
do nível do exercício com a exceção da prevenção articular; a `v3` explica o preparo do dia com a
fonte [43].

Nomes de modelo de IA não aparecem em prompt nenhum — isso é papel do
`config/litellm.yaml` (alias `planner`).
