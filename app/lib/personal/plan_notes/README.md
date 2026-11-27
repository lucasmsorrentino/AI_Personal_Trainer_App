# `plan_notes/` · leitor dos comentários do plano (RF-03, RF-06, RF-17, RF-18)

O serviço Coach grava o plano de treino no wger como uma rotina. O que o wger não modela vai em dois
textos: o **comentário do slot** diz o bloco da sessão e, quando há, a letra do superset; o
**comentário da entrada** diz o lado, a versão do treino a partir da qual o exercício entra, as
alternativas para máquina ocupada e a nota da IA. No app, esses textos chegam em `SlotData.comment` e
`SetConfigData.comment`; a tela do exercício os lê com este módulo e escreve a instrução por extenso
e as explicações (ver `lib/personal/workout/intro/`).

Este módulo transforma os dois textos em dados. É função pura, sem tela e sem estado, e serve de base
para a nota da série, a visão por blocos, a versão do dia, o timer por lado e a troca por alternativa.
**A fonte do formato é o serviço Coach**: o mesmo contrato está escrito nos dois repositórios e é
decisão do arquiteto (16/11/2026, revista em 17/11/2026); se um caso não fechar, é lá que se decide.

## O formato (contrato com o Coach)

```
comentário do slot    = bloco [ " · superset " letra ]
bloco                 = "Preparo" | "Força" | "Unilateral e estabilidade" | "Prevenção"
letra                 = "A" | "B" | "C" | "D"

comentário da entrada = [ lado " · " ] versão [ " · " implemento ] [ " Alt.: " alt [ " ou " alt ] ] [ sep nota ]
lado                  = "Esquerda" | "Direita" | "Cada lado" [ ", " início ] | "Alternado" [ ", " início ]
início                = "esquerda antes" | "direita antes"
versão                = "[curta]" | "[média]" | "[completa]"
                        seguida de espaço ou do fim do texto; colada a texto, não é versão
implemento            = "barra" | "1 halter" | "2 halteres" | "kettlebell"
alt                   = nome [ " (" id ")" ]        id: só dígitos, o id do exercício no wger
sep                   = " · " quando há alternativas ou implemento; " " quando não há nenhum dos dois
nota                  = texto livre; pode terminar em "…"
```

- «Esquerda» e «Direita»: a entrada é de um lado só (o exercício vem em duas entradas no mesmo slot).
- «Cada lado»: uma entrada só, e cada série vale para os dois lados, um lado inteiro e depois o outro.
- «Alternado»: uma entrada só, e cada série vale para os dois lados, trocando de lado a cada repetição.
- O «início» diz o lado que começa. O Coach sempre o grava em «Cada lado» e em «Alternado»; o leitor
  aceita os dois sem ele.
- Sem lado: exercício bilateral, ou rotina da versão 1 (sem lado e sem número da alternativa).
- O **implemento** (versão 3, T-179) diz o que carrega o peso e, com isso, o que o número da carga quer
  dizer: no halter e no kettlebell, o kg é o de cada um; na barra, o total, contando a barra (RF-03). Só
  entra em exercício com peso livre, logo depois da versão, com « · » antes; depois das alternativas,
  `· barra` é nota. As versões 1 e 2 não têm implemento, e o leitor continua lendo as três.
- O nome de uma alternativa pode vir encurtado com «…» antes do id.

Os caracteres são os do texto: o travessão do meio « · » é espaço, ponto médio (U+00B7), espaço; as
reticências são o caractere único «…» (U+2026).

## Regras de leitura

- `parseSlotComment` devolve o bloco e a letra do superset; texto fora do formato, ou vazio, é o bloco
  `unknown`, sem superset.
- `parseEntryComment` devolve lado, lado que começa (`first`, só em «Cada lado»/«Alternado» quando o
  comentário traz o início), versão, implemento (`Implement`, ou nulo), alternativas e nota da IA. O
  implemento só é lido na posição da gramática, e só se vier seguido do fim, de ` Alt.: ` ou de ` · `:
  `· barrinha` é nota.
- A **versão é a âncora**: sem `[curta]`/`[média]`/`[completa]` reconhecida, o texto inteiro vira a
  nota, sem lado e sem alternativas — é rotina feita à mão, e nada se perde. O marcador vale só com
  espaço (ou o fim do texto) depois dele; colado a texto, como em `[completa]XYZ`, não é marcador, e
  a nota fica inteira, sem lado e sem versão — a mesma regra do leitor do Coach
  (`personal-server/coach/mapping/notes.py`).
- Com alternativas, a nota começa depois do primeiro « · » que vem depois de «Alt.: »; sem
  alternativas, a nota é tudo o que vem depois da versão.
- `implementFor(comment:, exercise:, swapped:)` ([`exercise_implement.dart`](exercise_implement.dart))
  diz o implemento que a tela usa: o da nota e, sem ele, o equipamento do exercício no wger — barra
  (id 1) é `barbell`, halter (id 3) é `dumbbell`, um halter sem dizer quantos. Sem nenhum dos dois, devolve
  nulo e a tela mostra só o número, como antes. Linha **trocada** (alternativa ou outro exercício,
  `swapped`) ignora a nota, que descreve o exercício do plano: a carga não é convertida, e a convenção
  passa a ser a do equipamento do exercício novo.
- `PlanVersion.includes(entry)` diz se um exercício marcado `entry` entra no treino daquela versão
  (curta ⊂ média ⊂ completa).
- `raw` guarda sempre o texto recebido, sem mudança, e **o leitor nunca lança exceção**: texto fora do
  formato cai nas regras de «não reconhecido».

## Fora do escopo

Mostrar qualquer coisa na tela (quem usa o leitor tem ticket próprio), procurar o exercício
alternativo no banco local pelo nome ou pelo id, e escrever comentários: o app só lê.

## Testes

`test/personal/plan_notes/plan_notes_test.dart` cobre as quinze linhas da tabela de aceite (copiadas
à mão como literais), as linhas 16 a 18 e 19 da tabela da SPEC-004 versão 3 (o implemento), os blocos e o superset do comentário do slot, as nove combinações de
`includes`, os textos fora do formato e a regra do fim do marcador de versão (colado a texto, com e
sem lado).

```sh
flutter test --timeout 120s test/personal/plan_notes
```
