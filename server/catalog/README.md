# Catálogo de exercícios

`exercises.yaml` é a lista curada de exercícios que o planejador pode escolher —
nada fora dela entra no treino. Hoje são **92 exercícios**, mais 3 retirados que ficam no arquivo (ver «Carregar sai»); o plano é crescer
pouco e por PR, não por importação em massa.

## Como este catálogo foi escolhido (critério)

O treino é de **força geral com equilíbrio**: poucos básicos pesados, muito
trabalho unilateral e de estabilidade, mobilidade no preparo. Para isso, a lista
precisa sempre permitir um plano completo nos dois cenários de equipamento:

- **academia completa** — barra, rack, banco, halteres, polia etc.;
- **halteres e peso corporal** — treino em casa ou viagem com um par de halteres.

Cada padrão de movimento tem **pelo menos 2 opções em cada cenário**, com uma
exceção: **puxar vertical tem pelo menos 1 opção só com halteres e peso corporal**.
Puxadas verticais precisam em geral de barra fixa, polia ou elástico; nesse
cenário as remadas permitem cumprir a regra de puxar tanto quanto empurrar.
Não pode faltar: unilateral de joelho e de quadril, anti-rotação,
equilíbrio
com opção em dois apoios e em um só (a base escalonada e os olhos fechados ficam
na progressão, não no catálogo — ver as notas), mobilidade de tornozelo, quadril
e torácica (cada uma com opções para rodar, ver abaixo), e a prevenção (manguito, glúteo médio, panturrilha e tibial, core).
Os testes em `tests/catalog/test_catalog_content.py` travam essa cobertura:
exercício novo que a desequilibra reprova o CI.

Dentro disso, a escolha privilegia: exercícios que ensinam padrões úteis no
dia a dia (levantar do chão, empurrar, puxar), versões iniciante e
intermediário de cada padrão, e pouca sobreposição — se dois exercícios fazem a
mesma coisa, fica o mais simples de aprender.

## Mobilidade por região, nível e o que saiu

**Região da mobilidade.** Todo exercício de mobilidade traz o campo `mobility_region`, a região
do preparo que ele trabalha: `tornozelo`, `quadril`, `coluna_toracica`, `ombro_escapula` ou
`posterior_de_coxa`. É por ela que o preparo do dia escolhe: o treino usa uma região, o preparo
traz um exercício dela. Cada região tem ao menos 3 opções, porque o mesmo exercício de preparo entra
em no máximo 2 treinos por volta. Dentro do preparo tudo é mobilidade ou ativação e leva o
padrão `mobilidade` (método «por_amplitude»), mesmo o face pull ou a ponte de glúteo em um apoio.
`loaded_regions` segue sendo outra coisa: as regiões do corpo que restrição ou dor tiram do plano.

**Nível.** O campo `level` vale de verdade: fora do preparo, o validador reprova exercício de nível
abaixo da `experiencia` do perfil (`regra.nivel_do_exercicio`), e o planejador passa a experiência do
perfil ao validador. A prevenção da saúde articular (manguito, glúteo médio, panturrilha e tibial) fica
de fora da regra: esses padrões são todos de nível iniciante, sem progressão. Força, unilateral e
estabilidade, core e anti-rotação seguem a regra. Por isso os substitutos de academia
das áreas que o aluno achou fáceis (equilíbrio, anti-rotação, core, remada unilateral) entram em
nível intermediário. O nível é convenção do projeto, não classificação publicada: iniciante =
peso do corpo, um plano de movimento, sem carga externa; intermediário = carga externa leve, um só
apoio, amplitude extrema ou instabilidade.

**Carregar sai.** A caminhada do fazendeiro, a caminhada com peso de um lado e o levantar turco
deixaram o catálogo do planejador (o Lucas já carrega o mercado e as filhas; o turco saiu junto, porque
a spec diz que o catálogo do planejador não tem exercício de carregar). Continuam no wger. Como não
há mais carregar, a regra de toda sessão pede só anti-rotação.

**Exercício retirado: `planner: false` (T-187).** Retirar do planejador não apaga a entrada: o plano
em vigor pode usá-la (a regra é nunca apagar), e o Coach o lê pelo mesmo catálogo — o resumo do
progresso, o `coach plano mostrar` e o mapeador precisam do nome e dos dados dela. Por isso a entrada
fica no `exercises.yaml` com `planner: false` (campo opcional; o padrão é `true`, então nenhuma entrada
antiga muda). O que a marca faz:

- `Catalog.get` e `Catalog.entries` trazem a entrada retirada;
- `Catalog.available`, `Catalog.by_pattern` e `Catalog.compact_for_prompt` não a trazem: o catálogo
  do prompt, o filtro de disponibilidade e as candidatas do conserto são só do planejador;
- o validador reprova o plano novo que a usa, como principal (`catalogo.exercicio_fora_do_catalogo_do_planejador`)
  ou como alternativa (`catalogo.alternativa_fora_do_catalogo_do_planejador`), com a mensagem «saiu do
  catálogo do planejador»; o conserto retira a alternativa retirada;
- a entrada retirada segue as mesmas regras de conteúdo do resto (por exemplo, o implemento e o nome
  que o diz), e por isso as três de carregar levam «com um halter» e «com dois halteres» no nome.

Os testes de conteúdo que provam «carregar fora do catálogo do planejador» olham só as entradas com
`planner: true`.

**Implemento (T-178, spec revisão 46).** Todo exercício com peso livre (barra, halteres ou
kettlebell no `equipment`) traz o campo `implement`, que diz o que carrega a carga e o que o número
do kg quer dizer: `barra` (o kg é o total, contando a barra), `1 halter` e `2 halteres` (o kg é o de
cada halter) e `kettlebell` (o kg é o de cada um). Máquina, polia, elástico e peso do corpo ficam sem
o campo. O nome do exercício diz o mesmo: «Remada unilateral com um halter», «Desenvolvimento
sentado com dois halteres», «Supino reto com barra». Quem propõe exercício novo com peso livre
declara o implemento e escreve o nome por ele; os testes em `tests/catalog/test_catalog_content.py`
reprovam peso livre sem `implement`, `implement` que o equipamento não admite e nome que não bate com
o implemento. O mapeador grava o implemento nas notas do plano no wger (SPEC-004, versão 3). O
levantamento do wger tem duas entradas de rotação externa com um halter: «deitado de lado» (Side-lying
External Rotation) e «deitado» (Lying Rotator Cuff Exercise). O rolamento com barra fica sem
`implement`: a barra é a roda do exercício, sem carga em kg, e o teste o lista como exceção.

**Alternativas.** Os três exercícios que não tinham alternativa de mesma lateralidade ganharam
candidata: a remada unilateral com um halter (remada na polia e com landmine), o Pallof press na
polia (rolamento com barra e com fita de suspensão) e o agachamento profundo com apoio no rack
(alongamentos da rã e da borboleta, extensão torácica no banco). O rolamento trabalha anti-extensão,
e o catálogo o mantém em `anti_rotacao`: separar os dois padrões exigiria padrão novo no motor.

**O que o levantamento propôs e não entrou**, para o próximo PR decidir:

- **Bosu, roda abdominal, barra hexagonal e trenó:** equipamento fora do vocabulário. Valor novo
  de equipamento mexe no perfil, no app e nos prompts; fica para um ticket próprio.
- **Rotação torácica meio ajoelhado:** a UUID do wger é a variante que prende o pé com uma bola, e
  a bola já foi tirada do vocabulário.
- **Flexão nórdica:** avançada, pertence à prevenção, não ao preparo, e não há padrão de prevenção
  para ela.
- **Engatinhar com halter passando por baixo:** é alternado, e os exercícios alternados são os
  quatro decididos pelo arquiteto.
- **Alcance com halter, Pallof com passo, rolamento com elástico, caminhadas de kettlebell:**
  não existem no wger, e toda entrada precisa de UUID.
- **Remada na polia com apoio no banco inclinado:** a descrição da UUID no wger é de puxada.

Dois exercícios declaram equipamento acima do array do wger, pela execução curada: o step-up usa
halteres e banco (o texto do wger fala em barra) e a aterrissagem em um apoio usa a caixa.

Fonte da escolha do rolamento: Escamilla RF, Babb E, DeWitt R, Jew P, et al. *Electromyographic
analysis of traditional and nontraditional abdominal exercises: implications for rehabilitation
and training.* Phys Ther, 2006; 86(5):656–671. doi:10.1093/ptj/86.5.656 (PMID 16649890). Os
exercícios de mobilidade são convenção de uso corrente, sem ensaio que meça o ganho de cada um.

## Fontes de cada exercício

- **wger** (`# wger: …` na linha da uuid): quase todo o catálogo. A **UUID** é a
  mesma em qualquer instalação do wger; o id numérico é local e o Coach resolve
  na hora de escrever a rotina. Os nomes do arquivo são em PT-BR; o comentário
  traz o nome oficial no wger para conferência.
- **Exercício que não existe no wger**: entra com `# fonte: …` anotado na linha
  da uuid (ex.: free-exercise-db). Hoje não há nenhum — todo o catálogo veio do
  wger, verificado contra a API pública `wger.de` pelo teste `@pytest.mark.rede`
  (`COACH_TESTES_REDE=1 uv run pytest tests/catalog/test_catalog_content.py`).

**O equipamento declarado é o da execução, não o do array da API.** Em várias
entradas o wger lista só o halter, mas a descrição manda sentar ou deitar em
banco (desenvolvimento sentado, Arnold, crucifixo, elevações pélvicas e
panturrilha sentada);
ou lista nada, mas a execução segura um peso na mão (rotação externa deitado).
A tabela `EQUIPAMENTO_DA_EXECUCAO` do teste trava isso entrada a entrada — quem
propõe exercício novo declara tudo o que a execução dele precisa.

Conferimos **descrições e todas as imagens disponíveis** de cada entrada sem
equipamento ou só com halteres. Quando não há imagem, vale a descrição; se ela
for curta, essa limitação precisa ser considerada na revisão. O terra unilateral
com halter usa a variante com a mão no banco mostrada na imagem, embora o texto
descreva execução livre. A panturrilha sentada declara também a anilha sob os
antepés mostrada na imagem. O agachamento profundo assistido usa o rack como
apoio estável à frente. Esses apoios fazem parte das variantes curadas.

**Parede é ambiente, como o chão; não é equipamento.** O split squat com apoio
na parede/cadeira e o livro aberto ajoelhado ao lado da parede têm lista
vazia e informam o apoio no nome. No equilíbrio com olhos fechados, mantenha
parede ou apoio estável ao alcance, como orienta a fonte. Bola conta como
equipamento e não faz parte do vocabulário atual: a mobilidade que a exigia foi
substituída pela rotação torácica em quatro apoios.

### Notas de classificação (decisões de curadoria)

O wger agrupa por músculo; o motor precisa de **padrão de movimento**. Algumas
classificações merecem aviso:

- **Pullover com um halter no banco** e **puxada de dorsal com um halter** estão em
  «puxar vertical». O Pullover exige banco e fica fora do cenário só com halteres;
  a puxada de dorsal com um halter é a única opção desse padrão nesse cenário.
- **Equilíbrio**: a ordem da progressão é **mais tempo → base menor
  (apoio duplo, escalonado, unipodal, olhos fechados) → carga**. No escalonado,
  um pé fica à frente do outro. **A base escalonada e os olhos fechados
  não são exercícios à parte**: o planejador anota na prescrição em qual
  base a série é feita, como anota o lado dos exercícios unilaterais. Por
  isso o catálogo traz uma opção em dois apoios (a aterrissagem, a partir do
  snap down do wger) e outra em um apoio, e é isso que o teste exige.
- **Agachamento em passada com apoio na parede/cadeira** (Supported Split
  Squat) é o que a fonte descreve: um agachamento unilateral por repetições com apoio das mãos — antes
  era listado como equilíbrio, o que a descrição não sustenta.
- **Rotação torácica em quatro apoios** corresponde à UUID do lado esquerdo
  no wger. O planejador anota o lado na prescrição e executa os dois lados;
  cada lado não vira uma entrada diferente para aumentar a cobertura.
- **Alternado** (`alternating: true`): unilateral feito trocando de lado a cada
  repetição, como o afundo caminhando e o bird dog — a faixa segue por série e
  por lado. Marque só o exercício em que não dá para fazer um lado inteiro
  antes do outro, ou em que o costume é trocar a cada repetição.
- Exercícios alternados não podem usar `unit: segundos`. A instrução atual
  exige fazer o tempo de um lado e depois do outro, mas o timer conta uma vez
  só; como ainda não há caso real que precise dessa combinação, o catálogo a
  proíbe até a regra de execução ser definida.

## Como propor um exercício novo (PR)

1. Confirme que ele falta no [wger](https://wger.de/exercises/) e pense se
   enriquece algum padrão com poucas opções — o PR deve dizer qual.
2. Adicione a entrada ao final do grupo do padrão, no formato das outras:
   uuid do wger com `# wger: nome lá`, nome em PT-BR, e os campos do
   `CatalogEntry` (veja o cabeçalho do `exercises.yaml`). No `equipment`,
   confira a descrição e todas as imagens oficiais e declare tudo o que a
   **execução** da uuid exige (veja a nota sobre o array da API acima). Explicite
   no nome a posição e os apoios; registre se a fonte não trouxer imagem ou
   descrição detalhada. Acrescente as exigências de equipamento à tabela
   `EQUIPAMENTO_DA_EXECUCAO` antes de alterar os dados e confira o teste vermelho.
3. Ajuste a contagem do README se o total mudar.
4. Rode `uv run pytest tests/catalog/ -q` (com `COACH_TESTES_REDE=1` para
   validar a uuid) e `uv run ruff check .`.
5. Abra o PR com uma linha do porquê: qual padrão ganha a opção e em qual
   cenário de equipamento.

O Lucas revisa o catálogo uma vez (a revisão inicial da spec); depois disso ele
cresce por PR, e a barreira é o teste de cobertura e a revisão do PR.
