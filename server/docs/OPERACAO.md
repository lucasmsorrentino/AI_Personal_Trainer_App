# OPERAÇÃO — o mesociclo pela linha de comando

Como o plano de treino nasce, é lido, é aprovado e é trocado, sem sair da
stack. Para quem é o Lucas: os termos de treino aparecem explicados no próprio
`coach plano mostrar` e no glossário da spec — não é preciso dominar a
terminologia para operar isto (P-10).

Todos os comandos rodam **dentro do container do Coach**, com a stack de pé
(como subir: `docs/DEPLOY.md`):

```bash
docker compose exec coach coach plano gerar
```

## Os quatro comandos

| Comando | O que faz |
| --- | --- |
| `coach plano gerar` | A IA propõe um mesociclo; imprime o **id da versão** e um resumo |
| `coach plano mostrar <id>` | O plano inteiro em Markdown, em linguagem simples |
| `coach plano aprovar <id> [--inicio AAAA-MM-DD]` | Cria a rotina nova no wger; sem `--inicio`, começa amanhã |
| `coach plano rejeitar <id> --motivo "…"` | Recusa a proposta e grava o motivo |
| `coach progresso mostrar` | O texto do seu progresso no plano em vigor — o que a IA lê |

Opções de `gerar`: `--perfil` e `--catalogo` trocam os caminhos (os padrões são
`profile.yaml` e `catalog/exercises.yaml`; os aliases de modelo vêm de
`config/litellm.yaml`, enquanto as chaves de API ficam só nas variáveis de
ambiente).

## O fluxo da primeira semana

1. **Gerar a proposta**

   ```bash
   docker compose exec coach coach plano gerar
   ```

   O Coach carrega o perfil e o catálogo, chama a IA e valida a resposta em 3
   camadas (o LLM tenta até 3 vezes, com os erros devolvidos no prompt). O
   comando imprime algo como:

   ```
   Versão 3f9c2a4e-1b2c-4d5e-9f0a-1a2b3c4d5e6f
   Plano proposto: 6 semanas (5 de progressão + 1 de recalibração), 3 dias por semana (segunda, quarta e sexta). Modelo zai/glm-5.3, prompt v1, 1 tentativa.
   ```

   Guarde o id: é ele que `mostrar`, `aprovar` e `rejeitar` recebem. Se a IA não
   conseguir um plano que passe na validação, a versão fica «falhou» com as
   violações de cada tentativa — é só gerar de novo.

2. **Ler o plano**

   ```bash
   docker compose exec coach coach plano mostrar 3f9c2a4e-…
   ```

   Sai a justificativa, as semanas de progressão com cada dia por bloco
   (exercício, séries, faixa de repetições, RIR e descanso) e a semana de
   recalibração no fim (mais leve, para o corpo recuperar). RIR é «repetição na
   reserva»: RIR 2 é parar a série com duas repetições que ainda dava para
   fazer. Na F1 a carga em kg não vem do plano: você escolhe pelo RIR alvo.

3. **Aprovar (ou não)**

   ```bash
   docker compose exec coach coach plano aprovar 3f9c2a4e-…
   docker compose exec coach coach plano rejeitar 3f9c2a4e-… --motivo "volume alto demais"
   ```

   O que a aprovação faz, em ordem: pega uma trava no banco para impedir duas
   aprovações/rejeições ao mesmo tempo; confere que todo exercício existe no
   catálogo do wger; acha nas rotinas do wger a rotina vigente (mesmo que tenha
   sido criada antes do Coach); grava o snapshot dela (o wger não tem desfazer);
   se o início novo cai dentro dela, antecipa o fim dela para a véspera do
   início (a saída avisa: «A rotina «NOME» passou a terminar em dd/mm/aaaa.»);
   cria a rotina nova — começando como `[rascunho] Mesociclo <n>` e só ganhando
   o nome final quando o último exercício foi gravado; marca a versão como
   «ativo» e a anterior do Coach como «encerrado». Da rotina anterior só a data
   de fim pode mudar (`docs/spec.md` › «Modelo de dados», rev. 50): dias,
   exercícios, sessões e registros ficam como estão, e nada é apagado.

   Recusas comuns, todas antes de qualquer escrita:

   - **«O início … cairia antes da rotina vigente começar»** — o início escolhido
     é o dia em que a rotina vigente começa, ou antes; ela ficaria sem nenhum dia.
     Use `--inicio` com uma data a partir do dia que a mensagem diz.
   - **«exercício sem id local no catálogo deste wger»** — o plano usou um
     exercício que não existe nesta instância do wger; importe o catálogo antes.

   Aprovar de novo a mesma versão é erro: cada versão é aprovada uma vez só.

4. **Treinar**

   A rotina nova aparece no app do wger com o nome `Mesociclo <n> · dd/mm/aaaa`.
   A partir daí a semana roda no app; o Coach não mexe na rotina até o próximo
   mesociclo. O critério da fase F1 é este ciclo todo funcionar por uma semana
   real (`docs/spec.md` › Roadmap).

## Ver o seu progresso

```bash
docker compose exec coach coach progresso mostrar
```

Imprime **exatamente** o texto que a IA vai receber sobre o seu progresso no
plano aprovado em vigor (é o mesmo resumo que o planejador do próximo
mesociclo vai ler): o período decorrido, a adesão por semana (treinos feitos
contra os planejados), uma linha por treino com a versão estimada
(`curta`, `media` ou `completa`) e, por exercício do plano, as séries feitas,
as vezes que bateu o topo da faixa, as que ficou abaixo do piso, o RIR médio
contra o alvo, o 1RM estimado (fórmula de Epley com repetições feitas + RIR)
com a tendência, e a marca **estagnado** quando houver duas sessões seguidas
abaixo do alvo. Séries registradas sem vínculo com o plano são contadas como
ignoradas; exercícios fora do plano aparecem em uma linha própria.

O comando só lê (nenhuma escrita no wger nem no banco). Sem plano aprovado ou
sem nenhum treino registrado, a saída é uma frase só: «Sem histórico de treino
neste plano.». O texto leva datas, números e o feedback que você escreveu ao
fechar cada sessão (no app, o campo «Feedback para o seu Personal de IA»), e
continua sem nome, e-mail e ids — `docs/PRIVACIDADE.md` traz a observação para
quem usar o sistema com outras pessoas.

## Quando uma aprovação falha no meio

Se o wger ou o banco falharem durante a gravação, a mensagem do `aprovar` diz o
que aconteceu: a versão ficou «falhou» (com o motivo) e a rotina criada ficou no
wger com o nome começando por `[rascunho]` (inclusive quando a falha ocorre ao
ativar no banco após o último exercício, pois a sessão repõe o prefixo
`[rascunho]`) — **ela não é apagada**, porque o Coach nunca apaga nada no wger.
Se o próprio wger também cair bem na hora de repor o prefixo `[rascunho]`, a
mensagem avisa explicitamente qual nome final ficou lá para você renomear.
Se a falha vier antes de a rotina nova ser criada (por exemplo, ao antecipar o
fim da vigente), a mensagem diz que nenhuma rotina nova foi criada: não há
`[rascunho]` a descartar.

Quando a aprovação já tinha antecipado o fim da rotina anterior, a mensagem diz
para quando ele foi e para qual data voltar — a que estava no snapshot gravado
antes da aprovação. Para voltar, edite a data de fim dela na tela do wger; o
Coach não adia fim de rotina. Se o wger não respondeu à antecipação nem à
leitura que a conferiria, a mensagem começa por «Não deu para confirmar»:
confira o fim da rotina anterior no wger e, se ele estiver na véspera do início
novo, volte-o para a data que a mensagem diz.

Se o banco também falhar na hora de marcar a versão como «falhou», a mensagem
traz o mesmo relato do wger (rotina nova e antecipação, com as datas) e diz
«Também não consegui marcar a versão … como «falhou» no banco»: o estado dela
ficou sem confirmação. Com o banco de volta, confira a versão em
`coach.plan_version` antes de aprovar de novo.

O que fazer com um `[rascunho]` que sobrou:

1. **Confira** no wger (app ou web) até onde ela foi gravada; o snapshot da
   rotina anterior está em `coach.routine_snapshot`, e a versão «falhou» guarda
   o motivo em `coach.plan_version.reason`.
2. **Descarte-a com um toque humano**: renomeie no próprio wger (app ou
   interface web) para algo como `[descartado] Mesociclo <n>`. O Coach não faz
   isso sozinho — ele nunca edita rotina que não criou na hora; renomear pelo
   wger é seguro e não perde histórico. Apagar também é possível pelo wger, mas
   não recomendado: sem a rotina, os logs vinculados a ela perdem contexto.
3. **Siga em frente**: gere (`gerar`) uma proposta nova e aprove. A contagem do
   nome `Mesociclo <n>` considera apenas as versões que já ganharam vínculo de
   rotina ao chegar a `ativo` no Coach (versões em `falhou` não gravam o id da
   rotina parcial), então o número pode se repetir na próxima aprovação depois
   de um `[rascunho]` órfão.

## Carga em texto

Nem toda carga é um número de quilos: um elástico, uma polia regulada pelo furo,
uma máquina sem escala. Para esses casos, o menu de unidades do registro da série
tem a opção **«texto»**, e a carga vira um texto curto, de até 60 caracteres
(«elástico verde», «polia no furo 7»).

- **O que é a unidade «texto».** Uma unidade de carga do catálogo do wger, como
  `kg`, criada uma vez no deploy. Numa série com essa unidade, o peso fica vazio e
  o texto ocupa o lugar dele.
- **Onde o texto fica.** Na própria série, na coluna `weight_text` da tabela de
  séries do wger. Não há tabela à parte: o texto vai e volta com a série, pela API e
  pela sincronização do app.
- **Backup.** O backup diário copia o banco inteiro, então o texto das séries entra
  nele junto com o resto (`docs/BACKUP.md`).
- **Snapshot.** Os scripts que criam a coluna e a unidade gravam antes o snapshot das
  rotinas em `coach.routine_snapshot`, como toda escrita no wger; se o snapshot
  falhar, eles param sem escrever.
- **Passo a passo.** Criar a coluna e a unidade, trocar a imagem do wger, conferir,
  voltar atrás e o que fazer a cada atualização do wger estão em `docs/DEPLOY.md`,
  seção «7b. wger com a coluna de texto».

## Onde ficam as coisas

| O quê | Onde |
| --- | --- |
| Versões do plano (`proposto`/`ativo`/`encerrado`/`rejeitado`/`falhou`) | tabela `coach.plan_version` |
| Snapshot da rotina antes de cada escrita | tabela `coach.routine_snapshot` |
| Cada chamada à IA (tokens, latência, custo, erro) | tabela `coach.llm_call` |
| Perfil no momento de cada geração | tabela `coach.athlete_profile` (sem nome nem e-mail; do YAML fica só o hash) |
| Rotinas e treinos | wger (o Coach guarda só o que o wger não modela) |
| Carga em texto de uma série | coluna `weight_text` da tabela `manager_workoutlog` do wger |
