# Base de conhecimento de treino · v3

Explica **por que** existe cada regra do motor de treinamento, quão forte é a evidência e de onde ela vem. Não cria
nem muda regra: as ordens estão no *prompt do planejador* (o texto de instruções da IA que monta o plano) e no
*validador* (o código que confere o plano antes de ele ir ao app). Se este texto e o prompt discordarem, vale o
prompt. Os números são padrões iniciais, ajustáveis no perfil.

**Força da evidência**, do mais forte ao mais fraco:
- `consenso`: diretriz ou posicionamento oficial de uma entidade (ACSM, o Colégio Americano de Medicina do Esporte;
  OMS, a Organização Mundial da Saúde; sociedades científicas);
- `boa`: revisão sistemática ou meta-análise, isto é, um estudo que reúne e reanalisa muitos estudos;
- `moderada`: ensaios isolados (um ou poucos experimentos);
- `opinião de especialista`: prática e opinião de treinadores, sem estudo direto. Um número escolhido pelo projeto,
  sem estudo que o compare com outro, entra aqui.

Um número entre colchetes, como [2], aponta para as Fontes, no fim.

**Termos.** *Repetição*: um movimento completo, como descer e subir. *Série*: um bloco de repetições seguidas, sem
pausa. *Série de trabalho*: a série de verdade, sem o aquecimento. *Volume*: quantas séries de trabalho um músculo
recebe por semana. *Falha*: o ponto em que não sai mais nenhuma repetição com boa técnica. *RIR* (repetições na
reserva): quantas repetições ainda daria para fazer ao terminar a série; RIR 2 é parar sobrando duas. *Carga*: o
peso usado. *1RM*: a maior carga que se levanta uma vez só. *Unilateral*: exercício feito com um lado de cada vez;
*bilateral*: com os dois lados juntos. *Básico*: exercício pesado de várias articulações, como o agachamento
(descer e subir dobrando joelhos e quadril); *acessório*: exercício de apoio, mais leve. *Halter*: peso de mão.

## 1. Sequência de treinos, volta e recalibração

Os treinos formam uma *sequência* (Treino A, B, C, …), sem dia da semana: o próximo é o seguinte ao último feito,
no dia em que a pessoa puder. Uma *volta* é uma passada pela sequência e é a unidade de progressão: perder um dia
só adia o treino.
*Mesociclo* é um bloco de voltas de treino; *recalibração* (em inglês, *deload*) é a volta mais leve que o fecha.
**Regra:** 4 a 6 voltas de progressão (voltas em que o desafio sobe aos poucos, com mais carga ou mais
repetições, para o corpo continuar se adaptando) e depois 1 volta de recalibração, com metade das séries e as mesmas
cargas. A metade é arredondada para cima e nunca fica abaixo de 1: 4 séries viram 2, 3 viram 2, 1 continua 1.
- **Porquê:** organizar o treino em blocos com objetivo e progressão, o que se chama *periodização*, deu mais força
  máxima que treinar sempre igual numa meta-análise [7]. Treinadores usam a volta leve para baixar o cansaço
  acumulado e chegar inteiro ao bloco seguinte [8]. Cortar o volume a um terço manteve os ganhos em adultos jovens
  [9], e parar de vez uma semana rendeu menos força [10]: por isso a carga fica, só as séries caem, e todo
  exercício mantém ao menos uma série.
- **Evidência:** boa para periodizar [7]; opinião de especialista para a recalibração [8]; moderada para manter
  ganhos com menos volume [9][10]; o arredondamento é decisão do projeto.

## 2. Sessão-modelo em 4 blocos

**Regra:** o perfil diz os treinos por semana esperados (`treinos_por_semana`, padrão 3), só para estimar o
calendário. Os treinos são de *corpo inteiro* (pernas, tronco e braços no mesmo treino), de 50 a 70 min, em 4
blocos: preparo, força, unilateral e estabilidade, prevenção.
- **Porquê:** o ACSM recomenda treinar os grandes grupos musculares 2 a 3 dias por semana [3], e treinar cada
  músculo 2 vezes por semana rende mais massa que 1 [6]. O corpo inteiro em 3 dias dá essa frequência a todos os
  músculos sem sessões longas. Mais séries por semana dão mais massa muscular, numa relação de dose e resposta
  (quanto mais, mais ganho) [5].
- **Evidência:** consenso [3]; boa [5][6].

**Versões curta, média e completa.** Cada exercício diz a partir de qual versão entra. A curta (até 25 min) traz o
preparo e o essencial de força; a média vai até 40 min; a completa, até o limite do perfil. A curta é o começo da
completa: o preparo vem sempre primeiro e, logo depois dele, a força.
- **Porquê:** poucas variáveis explicam a maior parte do ganho de força (carga pesada, esforço alto, ao menos 2
  sessões por semana) [2], então o essencial feito num dia corrido vale mais que pular o treino. O preparo fica
  porque é ele que deixa o corpo pronto para a carga (§ 2.1).
- **Evidência:** consenso [2]; opinião de especialista para a ordem dos cortes.

### 2.1 Preparo do dia (9 a 14 min)
O preparo é o *RAMP* (Jeffreys, 2007 [43]): *Raise* (elevar a temperatura do corpo), *Activate and Mobilize* (ativar e
mobilizar os músculos e as articulações que o treino vai usar) e *Potentiate* (preparar para a intensidade da série).
O que o RAMP pede, e é o que o projeto adota, é um preparo **específico do treino do dia**, e não o mesmo aquecimento
para todo treino. Por isso o preparo tem de 2 a 3 exercícios, escolhidos do repertório por região do catálogo
(cada exercício de mobilidade traz a sua `mobility_region`): *mobilidade* (mover a articulação por toda a sua
*amplitude*, isto é, até onde ela vai, com controle) e ativação (exercício leve que "acorda" o músculo) das regiões que
os exercícios de força e de unilateral do dia carregam, mais um exercício de equilíbrio. Tornozelo, quadril, coluna
torácica (a parte de cima das costas) e ombro e escápula (as "asas" das costas que movem o ombro) são as regiões da
volta; o posterior de coxa entra quando o treino o carrega.
- **Variar ao longo da volta:** o mesmo exercício de preparo entra em no máximo 2 treinos da volta, e a volta cobre as
  quatro regiões ao menos uma vez. É convenção do projeto, para o preparo não virar rotina e para
  nenhuma região ficar de fora; o número (2 treinos) não vem de estudo.
- **Porquê:** aquecer melhora o desempenho em boa parte das medidas estudadas e quase nunca atrapalha [19].
  Programas que treinam equilíbrio e *propriocepção* (o senso de posição do corpo) reduzem lesões [21]. Para ganhar
  amplitude, mobilidade ativa com força funciona tanto quanto alongar [20]. Aquecer específico para o que o treino usa
  é a recomendação de quem desenha sessões curtas [42][43].
- **Evidência:** boa [19][20][21]; consenso para treinar equilíbrio toda semana [3]; opinião de especialista para o
  preparo específico do dia [43] e para os números (2 a 3 exercícios, 2 treinos).

### 2.2 Força (20–25 min)
1 ou 2 básicos, 3 a 5 séries de 3 a 6 repetições, RIR 2 a 3, descanso longo entre as séries.
- **Porquê:** a força cresce mais com cargas pesadas (≥ 80% do 1RM, o que dá poucas repetições) e com o exercício
  no começo da sessão, ainda descansado [2]. Chegar perto da falha quase não muda o ganho de força [13], então
  sobrar 2 ou 3 repetições dá o estímulo com menos cansaço e mais segurança. Cargas pesadas pedem 3 a 5 min de
  descanso [1].
- **Evidência:** consenso [1][2]; boa [13].

### 2.3 Unilateral e estabilidade (15–20 min)
*Afundo* (passo à frente, descendo o joelho de trás), *búlgaro* (agachamento numa perna, com o pé de trás num
banco), *terra unilateral* (tirar o peso do chão dobrando o quadril, apoiado numa perna), remada unilateral (puxar
o peso até o tronco, um braço por vez) e *anti-rotação* (resistir a uma força que tenta girar o
tronco); 6 a 12 repetições por lado, ou tempo.
- **Porquê:** o ACSM recomenda combinar exercícios bilaterais e unilaterais [1]. Num ensaio, o agachamento
  unilateral deu ganhos de força iguais aos do bilateral [16]. Com menos base de apoio, o unilateral pede
  estabilidade e mostra a diferença entre os lados (§ 6).
- **Evidência:** consenso [1]; moderada [16].

### 2.4 Prevenção (5–10 min)
*Manguito rotador* (os músculos pequenos que seguram o ombro no lugar), *glúteo médio* (o músculo do lado do
quadril que firma a bacia ao apoiar numa perna), panturrilha (a "batata da perna") e *tibial* (o músculo da frente
da canela), *core* (os músculos do tronco que firmam a coluna).
- **Porquê:** programas de exercício preventivo reduzem lesões, e os de força são os que mais reduzem [21].
  Trabalho específico de ombro (manguito e escápulas) reduziu problemas de ombro num ensaio com atletas [23] e é
  a base da reabilitação das escápulas [22].
- **Evidência:** boa [21]; moderada [23]; opinião de especialista [22].

## 3. Regras de equilíbrio do plano

*Padrão de movimento* é a família do exercício: puxar, empurrar, *dominante de joelho* (o joelho faz a maior parte
do movimento: agachamento, afundo), *dominante de quadril* (o quadril dobra: terra; *ponte*, subir o quadril
deitado de costas), anti-rotação e outros.

**Como o validador conta**, convenção por convenção, com o porquê. São decisões do projeto (fonte: a spec);
evidência: opinião de especialista, salvo onde há fonte entre colchetes.
- **Séries de trabalho por semana.** É o volume que dá o estímulo [5]; o aquecimento não dá.
- **Unilateral feito nos dois lados conta 1 série.** Cada perna (ou braço) recebeu uma série, não duas.
- **Preparo e mobilidade não contam.** São leves: contá-los fecharia uma regra sem dar o estímulo dela.
- **Puxar e empurrar somam horizontal e vertical.** *Horizontal*: remada e *supino* (empurrar a barra deitado).
  *Vertical*: *puxada* (trazer a barra do alto até o peito) e *desenvolvimento* (empurrar o peso acima da
  cabeça). O ombro é o mesmo nas duas direções, então vale o total.
- **Joelho × quadril: (maior − menor) ÷ maior ≤ 0,20.** 10 séries contra 8 dá 20% e passa; 10 contra 7 dá 30%
  e não passa.
- **Catálogo sem o padrão.** Se o *catálogo* (a lista de exercícios que o plano pode usar, depois do equipamento,
  das exclusões e das restrições que bloqueiam) não tem dominante de joelho, ou não tem de quadril, a regra joelho ×
  quadril não se aplica e o validador só avisa que o padrão está indisponível; o mesmo vale para o unilateral de
  pernas sem unilateral disponível. Pernas em 2 dias continua valendo. Não dá para exigir o que o equipamento não
  permite, e o aviso mostra a lacuna.
- **Pernas = dominante de joelho + dominante de quadril.** Panturrilha e tibial ficam de fora: são pequenos, de
  prevenção, e fechariam a regra sem trabalhar coxa e glúteo.
- **Dia de pernas** tem ao menos uma série de trabalho de joelho ou de quadril fora do preparo, porque o estímulo
  vem da série de trabalho.
- **Pesado** é o bloco de força; **treinos seguidos** são treinos vizinhos na sequência: o A e o B, o B e o C,
  e o último e o primeiro (depois do último vem o primeiro). O bloco de força é o que mais cansa, e o treino
  seguinte pode cair no dia seguinte.
  **Pernas contam como um grupo só:** joelho num treino e quadril no seguinte também são proibidos (agachamento
  no Treino A e terra no Treino B). Sem empurrar nem puxar no catálogo, essa regra não se aplica, o validador só
  avisa e vale a regra de cada padrão por vez.
- **Duração estimada.** A conta está no prompt do planejador, em «Como estimar a duração»; é pessimista de
  propósito e calibrada com a duração real dos treinos (medida de 24/11/2026: 280 s por exercício de
  preparo e 60 s por série fora do preparo).

**Puxar ≥ empurrar.**
- **Porquê:** até 36% das lesões ligadas à musculação são no ombro, e desequilíbrio muscular é um dos fatores
  apontados [24]. Puxar fortalece as costas e as escápulas, que estabilizam o ombro [22].
- **Evidência:** opinião de especialista [22][24].

**Joelho × quadril com diferença de até 20%.**
- **Porquê:** um plano só de agachamento deixa fracos os *posteriores da coxa* (os músculos de trás da coxa) e os
  glúteos. Programas com o *nórdico*, um exercício de posteriores, reduzem pela metade as lesões nesse músculo
  [17]. O teto de 20% é escolha do projeto.
- **Evidência:** boa para treinar o posterior [17]; opinião de especialista para o número.

**Unilateral ≥ 1/3 das séries de pernas.**
- **Porquê:** o unilateral dá a mesma força que o bilateral [16], com os ganhos do § 2.3. Um terço garante esse
  formato toda semana sem tirar espaço dos básicos pesados. A fração é escolha do projeto.
- **Evidência:** moderada [16]; opinião de especialista para o número.

**Pernas em pelo menos 2 dias.**
- **Porquê:** a OMS pede fortalecimento dos grandes grupos musculares em 2 ou mais dias por semana [4]. Treinar
  cada músculo 2 vezes por semana rende mais que 1 [6]. Sem esta regra, um plano sem pernas, ou com pernas num dia
  só, passaria no validador.
- **Evidência:** consenso [4]; boa [6].

**Anti-rotação em toda sessão.**
- **Porquê:** treina o core a segurar a coluna parada enquanto braços e pernas trabalham. Exercícios de pé com
  peso livre ativam o core tanto ou mais que os feitos em superfície instável [18]. É um trabalho curto que cansa pouco,
  então cabe em toda sessão.
- **Evidência:** consenso [18]; opinião de especialista para "toda sessão".

**Equilíbrio e mobilidade em toda sessão, no preparo.**
- **Porquê:** o ACSM inclui o treino *neuromotor* (equilíbrio, agilidade, coordenação) na rotina semanal [3], e
  programas com equilíbrio reduzem lesões [21]. No preparo eles também servem de aquecimento [19], então somam
  benefício sem tempo extra.
- **Evidência:** consenso [3]; boa [19][21].

**Mesmo padrão pesado em treinos seguidos: proibido (joelho e quadril contam como «pernas»).**
- **Porquê:** o músculo e o sistema nervoso precisam de recuperação entre sessões pesadas. O ACSM recomenda ao
  menos 48 h entre sessões de força do mesmo grupo muscular (Tabela 2, p. 1336) e, para as adaptações que dão
  massa e força, 48 a 72 h entre sessões (p. 1343) [3]. Com séries até a falha, o agachamento pesado deixou a
  velocidade mais baixa por até 72 h [39], e treinar até a falha atrasa a recuperação em 24 a 48 h [40].
  Agachamento (joelho) e terra (quadril) dividem glúteos e *eretores da coluna* (os músculos ao longo das costas
  que mantêm a coluna reta), então valem como um grupo só, «pernas». Nenhum ensaio comparou os dois em
  sessões seguidas: contá-los juntos é extrapolação. Como o treino seguinte pode cair no dia seguinte, a regra olha a
  sequência, não o calendário: a perna pesada cai em treinos alternados (A e C, por exemplo) e os outros treinos
  ficam com força de tronco; com três treinos, a perna pesada fica em um só.
- **Evidência:** consenso para ao menos 48 h entre sessões do mesmo grupo [3]; opinião de especialista para
  contar joelho e quadril como um grupo só; recuperação após séries até a falha: moderada [39][40].

**Encurtar a sessão: pares de antagonistas (empurrar com puxar) em superset, a forma preferida.**
- **Porquê:** o superset de antagonistas faz o mesmo volume em menos tempo: enquanto um grupo descansa, o oposto
  trabalha [41]. É a forma preferida de fazer a sessão caber no teto de minutos do perfil [42] — melhor que cortar
  série ou exercício. Na conta do validador, a rodada do par soma o trabalho dos dois exercícios e tem um descanso
  só, o do segundo.
- **Evidência:** revisão breve de pares de antagonistas [41]; revisão narrativa de treinos eficientes em tempo [42].

**Duração estimada até o limite do perfil.**
- **Porquê:** plano bom é plano feito, então a conta pessimista garante que ele caiba no tempo real. Como poucas
  variáveis mudam muito o resultado [2], vale mais um treino que cabe no tempo que um ideal sempre cortado. A conta
  é calibrada com a duração real dos treinos do próprio plano (medida de 24/11/2026).
- **Evidência:** opinião de especialista, apoiada em [2].

## 4. Métodos de progressão

A IA escolhe o método de progressão de cada exercício; o código executa.

**Na F1 (a primeira fase do app), o plano sai sem carga em kg.** Cada exercício traz séries, *faixa de
repetições* (em 8 a 12, o *piso* é 8 e o *topo* é 12), RIR alvo e descanso. A pessoa escolhe a carga da volta 1
pelo RIR alvo e sobe à mão pela dupla progressão (abaixo); a rotina repete a prescrição a cada volta. Os registros
da F1 alimentam o 1RM estimado; o cálculo de kg e o arredondamento chegam com o motor da F3 (a fase que calcula
as cargas). Por isso, na F1, a IA não escreve kg.
- **Porquê:** antes dos primeiros registros não existe 1RM estimado, e um kg chutado erraria para mais ou para
  menos. Escolher a carga pelo RIR ajusta o peso à pessoa e ao dia [11][14].
- **Evidência:** opinião de especialista [11][14]; a fase sem kg é decisão do projeto.

**Carga por esforço (básicos, com o motor da F3).** A carga-alvo vem do 1RM estimado. Se sobraram mais
repetições que o previsto, sobe 2,5–5%; se sobraram menos, mantém ou reduz.
- **Porquê:** o RIR ajusta a carga ao dia da pessoa, série a série [11]. É uma forma de *autorregulação*: ajustar
  o treino pela resposta do corpo, não por uma tabela fixa [14]. O ACSM recomenda subir 2 a 10% quando a carga
  ficou fácil [1].
- **Evidência:** consenso [1]; opinião de especialista [11][14].

**Dupla progressão (acessórios e unilaterais).** Primeiro sobe as repetições dentro da faixa; quando bate o topo
em todas as séries no esforço alvo, sobe o menor *incremento* (o menor salto de peso disponível) e volta ao piso.
- **Porquê:** é a regra do ACSM: subir a carga quando se fazem 1 ou 2 repetições acima do desejado [1]. Onde o
  salto de carga é grande (halteres, máquinas), as repetições fazem a ponte até o próximo peso. Voltar ao piso com
  o peso novo mantém o esforço perto do alvo.
- **Evidência:** consenso [1].

**Por dificuldade (equilíbrio e estabilidade).** Mais tempo, depois base menor (apoio duplo; escalonado, um pé à
frente do outro; unipodal, numa perna só; olhos fechados), só então carga.
- **Porquê:** no equilíbrio, o desafio vem da base e da informação que o corpo recebe (visão, pés), não do peso. O
  ACSM inclui o treino neuromotor na rotina semanal [3]. Tirar apoio antes de pôr carga aumenta o desafio sem
  somar o risco de cair segurando peso.
- **Evidência:** consenso para treinar [3]; opinião de especialista para a ordem da progressão.

**Por tempo (isometrias).** +5 a 10 s por volta até o teto, depois variação mais difícil. *Isometria* é segurar
uma posição sem mover a articulação, como a *prancha* (corpo reto, apoiado nos antebraços e nos pés).
- **Porquê:** isometrias dão ganhos reais de força e de massa muscular, e as feitas com o músculo alongado passam
  melhor para o movimento [25]. Somar tempo é o jeito mais simples de dar mais estímulo; depois do teto, a
  variação mais difícil evita séries longas demais.
- **Evidência:** boa [25].

**Por amplitude e controle (mobilidade).** Progride a posição; carga nunca é o alvo.
- **Porquê:** ganhar amplitude com força, movendo ativamente, funciona tanto quanto alongar [20]. A meta da
  mobilidade é mover bem e com controle em toda a amplitude, não levantar mais.
- **Evidência:** boa [20]; opinião de especialista para não usar carga.

## 5. Limites

São os freios do código: a IA não os fura.

**Subida máxima de 5% por sessão nos básicos; um incremento nos acessórios.**
- **Porquê:** o ACSM recomenda subir de 2 a 10% quando a carga ficou fácil [1]; o teto de 5% fica na metade de
  baixo dessa faixa, e um incremento por vez faz o mesmo nos acessórios. Subir aos poucos dá tempo de a técnica
  acompanhar o peso. A fonte não compara 5% com 10%: o teto é escolha conservadora do projeto,
  não número provado mais seguro.
- **Evidência:** consenso para a faixa [1]; opinião de especialista para o teto.

**Redução máxima de 10% sem dor relatada.**
- **Porquê:** reduzir um pouco tira o cansaço do dia sem jogar fora o estímulo, na linha da autorregulação [14].
  O limite impede que um dia ruim desmonte semanas de progresso. O número é escolha do
  projeto.
- **Evidência:** opinião de especialista [14].

**Cargas arredondadas para as anilhas e halteres do perfil.** *Anilha* é o disco de peso que vai na barra.
- **Porquê:** carga que não existe na academia não se executa. Arredondar dentro dos limites acima evita que o
  arredondamento vire uma subida maior que a permitida [1].
- **Evidência:** opinião de especialista (decisão do projeto).

**1RM estimado com repetições feitas + RIR; séries com RIR acima de 4 ficam fora.**
- **Porquê:** somar o RIR às repetições feitas estima quantas sairiam até a falha, e daí o 1RM.
  As fórmulas de estimativa erram mais quando há muitas repetições: o ideal é até 10 [15]. E as pessoas erram mais
  o RIR quanto mais longe da falha estão [12], então séries muito leves dariam uma estimativa ruim.
- **Evidência:** moderada [15]; boa [12].

**Duas sessões abaixo do alvo: mantém. Três: reduz 5–10% ou troca a variação** (outro exercício do mesmo padrão).
- **Porquê:** um dia ruim é ruído (sono, dia cheio); uma sequência é sinal. Dormir mal reduz a força nos
  exercícios compostos, os de várias articulações [28]. Na terceira, mudar a carga ou o exercício quebra a
  estagnação sem esperar o fim do bloco [14].
- **Evidência:** boa, com estudos fracos [28]; opinião de especialista para os números [14].

**Queda de desempenho com prontidão ruim: antecipa a recalibração.** *Prontidão* é o quanto o corpo está pronto
para treinar no dia (§ 7).
- **Porquê:** desempenho caindo junto com cansaço e mau humor é o primeiro sinal de *overreaching* (cansaço
  acumulado além do que a recuperação dá conta) [29]. Descansar cedo evita que vire um problema de semanas [29].
- **Evidência:** consenso [29].

**Dor 4 ou mais (de 0 a 10) numa região: nada que carregue a região progride, e a IA propõe substituição.**
- **Porquê:** na reabilitação de tendão, um ensaio mostrou que dá para continuar treinando com dor baixa e
  monitorada, sem piorar [30]. Acima de um limite, a carga sai da região, e a substituição mantém o resto do treino
  andando. O limite 4 é escolha do projeto.
- **Evidência:** moderada [30]; opinião de especialista para o número.

**Saída do LLM fora das regras: nova tentativa com o erro, até 3 vezes; depois mantém o plano anterior e avisa.**
*LLM* é o modelo de IA que escreve o plano.
- **Porquê:** é regra de software, não de treino: nenhum número sem validação chega ao treino. Devolver a lista de
  erros diz à IA exatamente o que corrigir, e o teto de 3 tentativas limita tempo e custo. Se nenhuma passar, vale o
  plano anterior, já validado, e o aviso conta que o plano novo não saiu.
- **Evidência:** opinião de especialista (decisão do projeto, sem estudo). Fonte: a spec, § Limites que a IA não
  fura.

## 6. Simetria

**Unilaterais começam pelo lado mais fraco; o outro lado iguala as repetições.** **Diferença acima de 10% por
duas semanas: uma série extra no lado fraco e alerta no relatório.**
- **Porquê:** diferença de força entre as pernas se associa a pior desempenho em salto e pedal [26]. Começar pelo
  lado fraco, ainda descansado, impede que o forte puxe a série; igualar as repetições evita que a diferença
  cresça. A série extra dá ao lado fraco mais volume, e o alerta deixa a pessoa acompanhar.
- **Evidência:** boa, mas só de associação [26]; opinião de especialista para os 10% e para a série extra.

## 7. Prontidão e outras atividades

**Nota de prontidão de 0 a 100** (check-in de sono, energia e dor, mais sono e FC de repouso do relógio contra a
média de 14 dias). *Check-in* é o questionário curto antes do treino; *FC de repouso* é a frequência cardíaca
(batimentos por minuto) em repouso.
- **Porquê:** acompanhar carga e recuperação com medidas simples e com a percepção do atleta é prática
  recomendada [27]. Comparar com a própria média, e não com uma tabela, respeita a variação de cada pessoa.
- **Evidência:** consenso [27].

**Nota baixa: mantém cargas e corta uma série dos acessórios. Muito baixa: sessão leve de técnica e mobilidade.**
- **Porquê:** com sono ruim cai a força nos compostos [28]. Cortar volume no dia ruim é autorregulação [14] e
  preserva o hábito sem acumular cansaço.
- **Evidência:** boa, com estudos fracos [28]; opinião de especialista [14].

**Pedal ou corrida longos ou intensos nas 24 h anteriores: nada de pernas pesadas no dia.** Sem dia da semana no
plano, o ajuste fica para o dia do treino (§ 7).
- **Porquê:** *treino concorrente* é combinar aeróbico (corrida, pedal) e força. Ele não atrapalha a força máxima
  nem o ganho de massa, mas reduz a força explosiva (a de salto e arranque), sobretudo quando os dois ficam
  próximos [32]; a interferência cresce com a frequência e a duração do aeróbico [31]. Num ensaio, 24 h de
  intervalo deram mais força que treinar logo em seguida [33].
- **Evidência:** boa [31][32]; moderada [33].

## 8. Recomposição corporal

*Recomposição* é ganhar músculo e perder gordura ao mesmo tempo.

**Peso em média móvel de 7 dias, cintura e passos entram no relatório.** *Média móvel de 7 dias* é a média dos
últimos 7 dias, refeita a cada dia.
- **Porquê:** a média de 7 dias tira o sobe-e-desce diário de água e intestino. A cintura é um sinal de saúde que
  o peso sozinho não mostra [36]; mais passos por dia se associam a menor mortalidade [37]. Na recomposição o peso
  pode mudar pouco enquanto o corpo muda [34].
- **Evidência:** consenso [36]; boa [37]; opinião de especialista [34] e para a média de 7 dias.

**Orientação alimentar só geral (proteína, regularidade); sem dieta prescrita nem metas agressivas.**
- **Porquê:** a recomposição acontece até em quem já treina, com treino de força e cuidado com a alimentação [34].
  Mais proteína ajuda a ganhar massa até cerca de 1,6 g por kg de peso por dia, sem ganho extra acima disso [35].
  Dieta prescrita e metas agressivas pedem acompanhamento de nutricionista, que o app não substitui.
- **Evidência:** boa [35]; opinião de especialista [34].

## 9. Segurança

**O app não substitui avaliação médica nem fisioterapia. Dor aguda, tontura ou dor no peito: parar e procurar
atendimento. A IA não diagnostica e encaminha diante de sinais de alerta.**
- **Porquê:** o ACSM pede avaliação médica a quem tem sinais ou sintomas de doença cardiovascular, metabólica
  ou renal [38]. Sinal de alerta pede um profissional, não um ajuste de plano.
- **Evidência:** consenso [38].

**Ombro que pede cuidado (restrição que só avisa).** A regra é **não bloquear**: usar os exercícios com execução
cuidadosa, sinalizar o cuidado e incluir toda semana trabalho de manguito rotador, escápulas e mobilidade torácica.
- **Porquê:** o trabalho de manguito e escápulas protege o ombro (§ 2.4) [22][23]. Bloquear tiraria justamente a
  força que protege o ombro; sinalizar deixa a pessoa ajustar carga e amplitude.
- **Evidência:** moderada [23]; opinião de especialista [22].

## 10. Como ler o seu progresso

Para o replanejamento. Antes de mudar o plano, olhe sono, prontidão e dor do período.

**Exercício estagnado.** Duas sessões abaixo do alvo: mantém a carga, porque pode ser um dia ruim [28]. Três:
reduz 5–10% ou troca a variação. Se vários exercícios estagnam juntos, o problema é cansaço geral: considere
antecipar a recalibração [29]. Fontes: [14][29]; números: prática de treinadores.

**RIR relatado longe do alvo.** RIR bem acima do alvo em várias sessões: a carga está leve, suba dentro dos
limites. RIR 0 com alvo 2–3: pesada demais, reduza. O RIR das séries pesadas e das últimas é mais preciso, e todo
mundo erra um pouco a estimativa [11][12]. Na F1, a IA não escreve kg: o ajuste vai como orientação à pessoa.

**Sessões puladas ou sempre feitas na versão curta.** O plano não cabe na vida. Prefira menos treinos na sequência
ou sessões mais curtas que sejam feitas, com força em 2 ou mais sessões por semana [2] e pernas em 2 treinos [4]. Ao
encurtar, o
preparo continua no começo de toda sessão e a força vem logo depois dele; saem primeiro os exercícios das versões
média e completa (§ 2). Fontes: [2][4]; o ajuste é prática de treinadores.

**Lado mais fraco que não alcança o outro.** Confira se ele começa as séries e se a série extra está sendo feita
(§ 6). Se a diferença continua depois de um mesociclo, ou vem com dor, sugira avaliação por um profissional, sem
diagnosticar [26][38]. Prática de treinadores.

## Fontes

1. American College of Sports Medicine. 2009. Progression models in resistance training for healthy adults (position stand). *Med Sci Sports Exerc*. doi:10.1249/MSS.0b013e3181915670
2. Currier BS et al. 2026. Resistance Training Prescription for Muscle Function, Hypertrophy, and Physical Performance in Healthy Adults: An Overview of Reviews (ACSM position stand). *Med Sci Sports Exerc*. doi:10.1249/MSS.0000000000003897
3. Garber CE et al. 2011. Quantity and quality of exercise for developing and maintaining cardiorespiratory, musculoskeletal, and neuromotor fitness in apparently healthy adults (ACSM position stand). *Med Sci Sports Exerc*. doi:10.1249/MSS.0b013e318213fefb
4. Bull FC et al. 2020. World Health Organization 2020 guidelines on physical activity and sedentary behaviour. *Br J Sports Med*. doi:10.1136/bjsports-2020-102955
5. Schoenfeld BJ, Ogborn D, Krieger JW. 2017. Dose-response relationship between weekly resistance training volume and increases in muscle mass: a systematic review and meta-analysis. *J Sports Sci*. doi:10.1080/02640414.2016.1210197
6. Schoenfeld BJ, Ogborn D, Krieger JW. 2016. Effects of Resistance Training Frequency on Measures of Muscle Hypertrophy: A Systematic Review and Meta-Analysis. *Sports Med*. doi:10.1007/s40279-016-0543-8
7. Williams TD et al. 2017. Comparison of Periodized and Non-Periodized Resistance Training on Maximal Strength: A Meta-Analysis. *Sports Med*. doi:10.1007/s40279-017-0734-y
8. Bell L et al. 2023. Integrating Deloading into Strength and Physique Sports Training Programmes: An International Delphi Consensus Approach. *Sports Med Open*. doi:10.1186/s40798-023-00633-0
9. Bickel CS, Cross JM, Bamman MM. 2011. Exercise dosing to retain resistance training adaptations in young and older adults. *Med Sci Sports Exerc*. doi:10.1249/MSS.0b013e318207c15d
10. Coleman M et al. 2024. Gaining more from doing less? The effects of a one-week deload period during supervised resistance training on muscular adaptations. *PeerJ*. doi:10.7717/peerj.16777
11. Helms ER et al. 2016. Application of the Repetitions in Reserve-Based Rating of Perceived Exertion Scale for Resistance Training. *Strength Cond J*. doi:10.1519/SSC.0000000000000218
12. Halperin I et al. 2022. Accuracy in Predicting Repetitions to Task Failure in Resistance Exercise: A Scoping Review and Exploratory Meta-analysis. *Sports Med*. doi:10.1007/s40279-021-01559-x
13. Robinson ZP et al. 2024. Exploring the Dose–Response Relationship Between Estimated Resistance Training Proximity to Failure, Strength Gain, and Muscle Hypertrophy: A Series of Meta-Regressions. *Sports Med*. doi:10.1007/s40279-024-02069-2
14. Greig L et al. 2020. Autoregulation in Resistance Training: Addressing the Inconsistencies. *Sports Med*. doi:10.1007/s40279-020-01330-8
15. Reynolds JM, Gordon TJ, Robergs RA. 2006. Prediction of one repetition maximum strength from multiple repetition maximum testing and anthropometry. *J Strength Cond Res*. doi:10.1519/R-15304.1
16. Speirs DE et al. 2016. Unilateral vs. Bilateral Squat Training for Strength, Sprints, and Agility in Academy Rugby Players. *J Strength Cond Res*. doi:10.1519/JSC.0000000000001096
17. van Dyk N, Behan FP, Whiteley R. 2019. Including the Nordic hamstring exercise in injury prevention programmes halves the rate of hamstring injuries: a systematic review and meta-analysis of 8459 athletes. *Br J Sports Med*. doi:10.1136/bjsports-2018-100045
18. Behm DG et al. 2010. Canadian Society for Exercise Physiology position stand: The use of instability to train the core in athletic and nonathletic conditioning. *Appl Physiol Nutr Metab*. doi:10.1139/H09-128
19. Fradkin AJ, Zazryn TR, Smoliga JM. 2010. Effects of warming-up on physical performance: a systematic review with meta-analysis. *J Strength Cond Res*. doi:10.1519/JSC.0b013e3181c643a0
20. Afonso J et al. 2021. Strength Training versus Stretching for Improving Range of Motion: A Systematic Review and Meta-Analysis. *Healthcare*. doi:10.3390/healthcare9040427
21. Lauersen JB, Bertelsen DM, Andersen LB. 2014. The effectiveness of exercise interventions to prevent sports injuries: a systematic review and meta-analysis of randomised controlled trials. *Br J Sports Med*. doi:10.1136/bjsports-2013-092538
22. Cools AM et al. 2014. Rehabilitation of scapular dyskinesis: from the office worker to the elite overhead athlete. *Br J Sports Med*. doi:10.1136/bjsports-2013-092148
23. Andersson SH et al. 2017. Preventing overuse shoulder injuries among throwing athletes: a cluster-randomised controlled trial in 660 elite handball players. *Br J Sports Med*. doi:10.1136/bjsports-2016-096226
24. Kolber MJ et al. 2010. Shoulder injuries attributed to resistance training: a brief review. *J Strength Cond Res*. doi:10.1519/JSC.0b013e3181dc4330
25. Oranchuk DJ et al. 2019. Isometric training and long-term adaptations: Effects of muscle length, intensity, and intent: A systematic review. *Scand J Med Sci Sports*. doi:10.1111/sms.13375
26. Bishop C, Turner A, Read P. 2018. Effects of inter-limb asymmetries on physical and sports performance: a systematic review. *J Sports Sci*. doi:10.1080/02640414.2017.1361894
27. Bourdon PC et al. 2017. Monitoring Athlete Training Loads: Consensus Statement. *Int J Sports Physiol Perform*. doi:10.1123/IJSPP.2017-0208
28. Knowles OE et al. 2018. Inadequate sleep and muscle strength: Implications for resistance training. *J Sci Med Sport*. doi:10.1016/j.jsams.2018.01.012
29. Meeusen R et al. 2013. Prevention, diagnosis, and treatment of the overtraining syndrome: joint consensus statement of the ECSS and the ACSM. *Med Sci Sports Exerc*. doi:10.1249/MSS.0b013e318279a10a
30. Silbernagel KG et al. 2007. Continued sports activity, using a pain-monitoring model, during rehabilitation in patients with Achilles tendinopathy: a randomized controlled study. *Am J Sports Med*. doi:10.1177/0363546506298279
31. Wilson JM et al. 2012. Concurrent training: a meta-analysis examining interference of aerobic and resistance exercises. *J Strength Cond Res*. doi:10.1519/JSC.0b013e31823a3e2d
32. Schumann M et al. 2022. Compatibility of Concurrent Aerobic and Strength Training for Skeletal Muscle Size and Function: An Updated Systematic Review and Meta-Analysis. *Sports Med*. doi:10.1007/s40279-021-01587-7
33. Robineau J et al. 2016. Specific Training Effects of Concurrent Aerobic and Strength Exercises Depend on Recovery Duration. *J Strength Cond Res*. doi:10.1519/JSC.0000000000000798
34. Barakat C et al. 2020. Body Recomposition: Can Trained Individuals Build Muscle and Lose Fat at the Same Time? *Strength Cond J*. doi:10.1519/SSC.0000000000000584
35. Morton RW et al. 2018. A systematic review, meta-analysis and meta-regression of the effect of protein supplementation on resistance training-induced gains in muscle mass and strength in healthy adults. *Br J Sports Med*. doi:10.1136/bjsports-2017-097608
36. Ross R et al. 2020. Waist circumference as a vital sign in clinical practice: a Consensus Statement from the IAS and ICCR Working Group on Visceral Obesity. *Nat Rev Endocrinol*. doi:10.1038/s41574-019-0310-7
37. Paluch AE et al. 2022. Daily steps and all-cause mortality: a meta-analysis of 15 international cohorts. *Lancet Public Health*. doi:10.1016/S2468-2667(21)00302-9
38. Riebe D et al. 2015. Updating ACSM's Recommendations for Exercise Preparticipation Health Screening. *Med Sci Sports Exerc*. doi:10.1249/MSS.0000000000000664
39. Belcher DJ et al. 2019. Time course of recovery is similar for the back squat, bench press, and deadlift in well-trained males. *Appl Physiol Nutr Metab*. doi:10.1139/apnm-2019-0004
40. Morán-Navarro R et al. 2017. Time course of recovery following resistance training leading or not to failure. *Eur J Appl Physiol*. doi:10.1007/s00421-017-3725-7
41. Robbins DW, Young WB, Behm DG, Payne WR. 2010. Agonist-antagonist paired set resistance training: a brief review. *J Strength Cond Res*. doi:10.1519/jsc.0b013e3181f00bfc
42. Iversen VM, Norum M, Schoenfeld BJ, Fimland MS. 2021. No Time to Lift? Designing Time-Efficient Training Programs for Strength and Hypertrophy: A Narrative Review. *Sports Med*. doi:10.1007/s40279-021-01490-1
43. Jeffreys I. 2007. Warm-up revisited: the RAMP method of optimizing warm-ups. *Professional Strength and Conditioning*, 6:12–18 (periódico da UKSCA, sem DOI)
