# DEPLOY — runbook do notebook

Como subir e atualizar a stack (wger 2.7 + Postgres + PowerSync + Coach) no notebook
Linux sempre ligado. Serve tanto para o Lucas quanto para um agente com SSH via
Tailscale (P-06): os comandos rodam em ordem, sem passo interativo — exceto os
marcados como **[Lucas]**, que pedem `sudo` ou a senha dele.

> [!IMPORTANT]
> **`TIME_ZONE=America/Sao_Paulo` precisa estar certo ANTES do primeiro `up` e nunca
> mais muda.** A migração da 2.7 converte as datas das sessões usando esse fuso, e ele
> continua sendo o fallback de quem ainda não reportou o próprio. Trocá-lo depois
> desloca os dias de treino passados. Confira no `.env` antes de subir pela primeira
> vez; depois disso, não toque mais nessa linha.

## 0. Pré-requisitos — **[Lucas]** (pedem `sudo`)

Uma vez por notebook:

```bash
# Docker Engine + compose plugin (docs.docker.com/engine/install/ubuntu)
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"   # faça login de novo depois

# Tailscale com MagicDNS e certificados HTTPS
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
# No console admin do tailnet (login.tailscale.com): DNS › MagicDNS ON e
# HTTPS › Enable certificates. Anote o nome MagicDNS do notebook:
tailscale status --self
# → algo como notebook.tailnet.ts.net (daqui em diante, <fqdn>)

# Não suspender ao fechar a tampa (o notebook fica sempre ligado). Por drop-in
# em logind.conf.d: vale por cima do logind.conf e sobrevive a atualizações do
# pacote. O systemd 255 não tem `reload` para o logind, então é `restart`.
sudo tee /etc/systemd/logind.conf.d/10-no-lid-suspend.conf >/dev/null <<'EOF'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
EOF
sudo systemctl restart systemd-logind
# Conferir (sem sudo) — a resposta deve ser `s "ignore"`:
busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitch
```

### Vigia do Wi-Fi

**Por quê:** em 26/11/2026, uma falha de associação com o roteador deixou o Wi-Fi do notebook
parado em `need-auth` (esperando alguém digitar a senha) das 03:31 às 08:24, sem nova
tentativa do NetworkManager, e a stack ficou fora da rede esse tempo todo.

O vigia roda a cada 2 minutos e lê o estado do `wlo1` pelo código numérico do NetworkManager,
que não depende do idioma. Conectado (100) ou conectando (40, 50 e 70 a 90), não faz nada;
esperando a senha (60), espera 60 s e confere de novo; em qualquer outro caso, pede a
reconexão com a senha que já está guardada no sistema — não mexe no perfil do Wi-Fi. O nome
da interface (`wlo1`) é o do notebook e está fixo no script.

Este é o único passo da seção que precisa do código no notebook: rode depois do passo 1, de
dentro da cópia (`~/personal-server`). É idempotente — rodar de novo só sobrescreve os três
arquivos e reativa o timer. No fim, o instalador lista o timer e o resultado da primeira
execução, que deve ser `success`:

```bash
sudo bash deploy/wifi-watchdog-install.sh

# Conferir — o timer aparece na lista, com a próxima execução a até 2 min:
systemctl list-timers wifi-watchdog.timer
# O que o vigia fez. Ficar vazio é o normal: ele só registra quando age.
journalctl -t wifi-watchdog

# Desfazer:
sudo systemctl disable --now wifi-watchdog.timer
sudo rm /etc/systemd/system/wifi-watchdog.{service,timer} /usr/local/sbin/wifi-watchdog
sudo systemctl daemon-reload
```

No journal, cada linha do vigia é uma destas, na ordem em que ele age:

- `wlo1 no estado <código>; pedindo reconexão` — antes de pedir a reconexão
  (`desconhecido` no lugar do código se o NetworkManager não respondeu);
- `wlo1 reconectado` — a reconexão deu certo;
- `reconexão de wlo1 falhou; nova tentativa em 2 minutos` — o `nmcli device connect`
  falhou; o vigia tenta de novo na próxima execução.

Se mudar o instalador, rode o teste do vigia, que o executa com um `nmcli` falso:
`uv run pytest -q tests/deploy/test_wifi_watchdog.py`.

## 1. Levar o código ao notebook — sem GitHub

O repo ainda não está no GitHub (P-19/P-20). O código sai da máquina de quem implanta
por SSH do Tailscale (acesse pelo nome MagicDNS ou o IP 100.x), de uma destas formas:

Com `rsync` (Linux/macOS), espelhando o diretório:

```bash
rsync -az --delete \
  --exclude='.git' --exclude='.venv' --exclude='__pycache__' \
  --exclude='.env' --exclude='profile.yaml' --exclude='.esteira' \
  ./ <usuario>@<fqdn>:personal-server/
```

Sem `rsync` (o Windows dos agentes não tem), pelo `git archive` da branch que será
implantada, extraída com `tar` no notebook:

```bash
git archive --format=tar HEAD | ssh <usuario>@<fqdn> 'mkdir -p personal-server && tar -x -C personal-server'
```

O `tar -x` sobrescreve os arquivos existentes, mas não apaga os que saíram do repo;
para espelhar de verdade, prefira o `rsync`. Os `--exclude` do `rsync` — e o fato de
o `git archive` só levar o que está no git — protegem o `.env` e o `profile.yaml` do
notebook (nunca sobrescritos nem copiados para fora). Todo o resto deste runbook
roda **no notebook**, dentro de `~/personal-server`.

## 2. Segredos — nascem e ficam no notebook

```bash
./deploy/generate-env.sh <fqdn>
```

Gera o `.env` (permissão 600) com: `SECRET_KEY`, senhas do Postgres (`wger`,
`powersync_storage`, `coach`), `COACH_API_TOKEN`, `SITE_URL`, `POWERSYNC_URL`,
`CSRF_TRUSTED_ORIGINS`, as URIs do banco e o par de chaves JWT (RS256) gerado pelo
próprio wger — tudo antes do primeiro `up`, para o PowerSync validar tokens com a
chave certa desde a primeira migração.

Falta **[Lucas]** colar à mão (o script deixa em branco):

- `ANTHROPIC_API_KEY` — a chave da API da Anthropic, que o planejador usa (Claude Opus 5.5);
  sem ela, a geração do plano cai na reserva da Z.ai;
- `ZAI_API_KEY` — a chave do plano Z.ai (P-05);
- `NTFY_URL` — só na F1 (T-028); pode ficar vazia até lá.

O `BACKUP_RCLONE_CONFIG` não fica vazio: o compose exige um valor para montar o
`rclone.conf` no serviço de backup, então o script preenche `/dev/null` —
placeholder da F0, quando ainda não há remote configurado (o backup diário
falha mansamente e o agendador segue no ar). Na F1 (T-030), troque pela linha
real (ex.: `/home/<usuario>/.config/rclone/rclone.conf`, ver docs/BACKUP.md).

Confira o `TIME_ZONE` (ver o aviso no topo) e o `SITE_URL=https://<fqdn>`.

## 3. Perfil do Coach

O compose monta `./profile.yaml` como somente leitura no Coach. Se ainda não existir
no notebook, crie o mínimo:

```bash
printf '# perfil do Lucas (P-01)\n' > profile.yaml
```

## 4. Primeira subida

Antes do primeiro `up`, confira que as portas publicadas pelo compose
(`127.0.0.1:8081` do wger, `127.0.0.1:8082` do PowerSync e `127.0.0.1:8083` do
Coach, a menos que `WGER_HTTP_PORT`/`POWERSYNC_HTTP_PORT`/`COACH_HTTP_PORT`
mudem no `.env`) não colidem com serviços que já rodam no notebook — pode haver
containers de outras stacks no mesmo host:

```bash
ss -tln | awk '{print $4}' | sort -u   # portas TCP já escutando
```

Se colidir, mude a porta no `.env` antes de subir; nunca derrube o serviço que já
estava no ar. Depois:

```bash
docker compose config -q          # valida o compose e o .env
docker compose up -d --wait       # sobe tudo e espera todos ficarem healthy
docker compose ps                 # todos os serviços devem mostrar (healthy)
python3 deploy/smoke.py           # wger /api/v2/, PowerSync e Coach /health
```

O smoke confere o `/api/v2/` do wger, o liveness do PowerSync e o `/health` do Coach;
se algo falhar, ele sai com código diferente de zero e diz o quê. Na primeira subida o
wger roda as migrações (o `--wait` demora alguns minutos).

> [!WARNING]
> **Primeira subida é mais lenta que o healthcheck do `web`.** O pre-boot da
> imagem (migrações + fixtures + `collectstatic` de ~11 mil arquivos + migração
> de novo) pode passar dos 5 min de `start_period` do healthcheck. O
> `up -d --wait` então termina com `dependency web failed to start` **sem nada
> estar quebrado**: o container segue no pre-boot. Confira com
> `docker compose logs -f web` até aparecer `Listening at: http://0.0.0.0:8000`
> (gunicorn) e o `docker compose ps` mostrar `web ... (healthy)`; depois repita
> `docker compose up -d --wait` para subir o resto (nginx, PowerSync, celery).
> Não faça `down` nem recrie o container: a migração já rodou.

O `web`, o `celery_worker` e o `celery_beat` rodam a imagem derivada do wger, que o
primeiro `up` constrói de `deploy/wger/` (§7b). Com o `web` e o `coach` healthy (o
`coach` migra o schema `coach` ao subir, e os scripts gravam nele o snapshot das
rotinas antes de escrever), crie a coluna da carga em texto e a unidade «texto», uma
vez:

```bash
sh deploy/wger/add-weight-text-column.sh    # → weight_text character varying(60) NULL
sh deploy/wger/add-weight-unit.sh texto     # → o id da unidade (um número)
```

Cada um avisa no stderr `snapshot gravado em coach.routine_snapshot: N linha(s)`.

## 5. Usuário do wger — **[Lucas]** (a senha é dele)

```bash
docker compose exec web python3 manage.py createsuperuser
```

Passo interativo de quem é dono da conta: usuário, e-mail e senha do Lucas. O app
wger 2.1.2 loga com essa conta. O registro aberto fica `False` no `.env`
(`ALLOW_REGISTRATION=False`).

> [!WARNING]
> A imagem fixada `docker.io/wger/server:2.7.0` cria o usuário `admin` com a
> senha padrão da imagem **apenas quando a base ainda não tem nenhum usuário**
> (no `tasks.py` da imagem, o pre-boot só chama `create_or_reset_admin` em base
> vazia, ou pela tarefa explícita). Depois do primeiro start, com a base já
> populada, trocar a senha ou desativar o `admin` **persiste** entre restarts —
> o bootstrap não roda o reset de novo. A conta do Lucas é a do
> `createsuperuser` acima; o que fazer com o `admin` (desativar, trocar a
> senha) é decisão do dono do tailnet. Enquanto o serve publica só para o
> tailnet, nada sai da rede privada.

## 5b. Acesso do Coach ao wger — **[Lucas]** (a senha é dele)

O `coach progresso mostrar` e o `coach plano aprovar` leem três variáveis do `.env`
da raiz para falar com o wger. Preencha as três, com a conta criada no passo 5:

```bash
COACH_WGER_URL=http://web:8000
COACH_WGER_USER=<usuario-do-passo-5>
COACH_WGER_PASSWORD=<senha-do-passo-5>
```

`http://web:8000` é o endereço interno da stack (o nome do serviço `web` no compose),
não o endereço publicado. A senha é digitada por você, no próprio notebook, e nunca vai
para arquivo versionado nem para relatório. O `.env` fica fora do git.

Recrie só o Coach, para ele ler o `.env` novo:

```bash
docker compose up -d coach
```

Conferência, que só lê o wger:

```bash
docker compose exec coach coach progresso mostrar
```

Se a resposta for «wger não configurado», alguma das três variáveis está vazia no `.env`
ou o Coach não foi recriado depois da edição.

## 6. Publicar com HTTPS no Tailscale

O `tailscale serve` só roda sem `sudo` depois de definir o operador, uma vez por
notebook — **[Lucas]**:

```bash
sudo tailscale set --operator=$USER
```

Depois, publique com o script:

```bash
sh deploy/tailscale-serve.sh
```

O script é idempotente e nunca escreve às cegas: lê o retrato do serve
(`tailscale serve status --json`) e classifica cada porta **antes** de publicar
qualquer coisa — porta livre publica; rota **exatamente igual** à desta stack
fica como está (rodar de novo não publica nada); **qualquer outra coisa** na
porta — proxy para outro destino, handler de arquivo/texto/redirect, proxy só
num subcaminho em vez do `/`, `TCPForward`, Funnel ligado — aborta com erro
citando a porta e o que está lá, sem publicar nada. Também nunca usa o comando
de reset: no notebook podem existir rotas de outras stacks, que não são deste
repo.

Os três destinos são as portas loopback publicadas pelo compose
(`127.0.0.1:8081`/`8082`/`8083`), fixas no host — não mudam quando os
containers são recriados. O script lê essas portas na ordem do Compose
(`${WGER_HTTP_PORT:-8081}` e irmãs, com o `.env` da raiz carregado), mas é a
presença que decide a fonte: a variável definida no ambiente vale o valor
dela — mesmo vazia; senão vale a última linha `NOME=` do `.env` — mesmo vazia
(apenas `WGER_HTTP_PORT`, `POWERSYNC_HTTP_PORT` e `COACH_HTTP_PORT`; aspas em
volta e fim de linha CR são tolerados, sem `source` e sem imprimir outra linha
dele); senão o padrão. O valor escolhido tem de ser inteiro de 1 a 65535:
valor vazio ou inválido aborta com erro citando o nome, antes de publicar
qualquer coisa. Aqui é de propósito que isso difere do Compose — que, com
valor vazio, aplicaria o padrão: valor vazio é erro de configuração, e o
script falha alto em vez de adivinhar a porta.

Publica, no nome MagicDNS do notebook:

| Serviço | URL |
| --- | --- |
| wger | `https://<fqdn>` |
| PowerSync | `https://<fqdn>:8443` |
| Coach | `https://<fqdn>:10000` |

O `.env` já aponta `SITE_URL=https://<fqdn>` e `POWERSYNC_URL=https://<fqdn>:8443` — é
essa URL que o wger anuncia ao app 2.1.2, que a usa em primeiro lugar (com fallback
para `https://<fqdn>/ps/`, que o nginx também publica).

Prova final, pelos endereços públicos — o smoke roda de **outra** máquina do
tailnet (o `--coach-url` cobre o Coach pela URL pública; sem ele, a checagem do
Coach exige `docker compose` no notebook):

```bash
python3 deploy/smoke.py \
  --wger-url https://<fqdn> \
  --powersync-url https://<fqdn>:8443 \
  --coach-url https://<fqdn>:10000
```

Ou, rápido, com `curl`:

```bash
curl -fsS "https://<fqdn>/api/v2/" >/dev/null && echo wger OK
curl -fsS "https://<fqdn>:8443/probes/liveness" >/dev/null && echo powersync OK
curl -fsS "https://<fqdn>:10000/health" && echo coach OK
```

## 7. Atualizar a stack

Sempre na ordem: a nota da 2.7 manda **parar o PowerSync durante as migrações** —
senão o serviço replica um esquema que está mudando debaixo dele.

```bash
# na máquina de origem, se o código mudou (mesmo transporte do passo 1)
rsync -az --delete --exclude='.git' --exclude='.venv' --exclude='__pycache__' \
  --exclude='.env' --exclude='profile.yaml' --exclude='.esteira' \
  ./ <usuario>@<fqdn>:personal-server/

# no notebook:
# `pull` só traz imagem de registro. Coach e backup são build local, e o
# `up -d` não reconstrói um contexto que mudou (provado em 09/11/2026: com o
# contexto alterado, o `up` responde "Running" e não builda). Sem o `build`,
# o código novo chega ao disco do notebook, mas os contêineres seguem na
# imagem velha — o `--version` não denuncia, porque é fixo no código.
# O wger também é build local (imagem derivada, §7b): o `pull` pula as imagens
# que o compose constrói; sem o `--ignore-buildable` ele falha ao tentar baixá-las.
docker compose build coach backup web celery_worker celery_beat
docker compose pull --ignore-buildable
docker compose stop powersync
docker compose up -d web                    # roda as migrações com o PowerSync parado
docker compose up -d                        # volta tudo
# o nginx guarda o IP do contêiner recriado: ele só resolve o `upstream wger` quando
# carrega a configuração, e sem a recarga todas as rotas respondem 502
docker compose exec nginx nginx -s reload
sh deploy/tailscale-serve.sh                # idempotente: só publica o que faltar
python3 deploy/smoke.py
```

Depois de atualizar o wger, confira no upstream se
`deploy/powersync/sync_rules.yaml` mudou (a nota da 2.7 menciona mudanças nas sync
rules); se mudou, copie a versão nova antes do `up`. `TIME_ZONE` nunca muda (aviso no
topo).

### Migração — `.env` gerado antes da variável `X_FORWARDED_PROTO_HEADER_SET`

Stack implantada antes dessa linha no `.env`? Não regenere o arquivo (as senhas do banco
mudariam junto): acrescente a linha à mão, sem regenerar, junto ao bloco do wger, recrie
o `web` e recarregue o nginx:

```bash
# no .env, junto ao bloco do wger: X_FORWARDED_PROTO_HEADER_SET=True (à mão, sem regenerar)
docker compose up -d web
docker compose exec nginx nginx -s reload
# o `next` da paginação tem de sair com https://:
curl -s 'https://<fqdn>/api/v2/exercise-translation/?limit=1' | grep -o '"next":"[^"]*"'
```

## 7b. wger com a coluna de texto

A carga de uma série pode ser um texto curto («elástico verde», «polia no furo 7»),
escolhido pela unidade «texto» do registro (RF-20). O texto fica na própria série,
na coluna `weight_text` da tabela `manager_workoutlog` do wger. A imagem original
do wger descarta campo que não conhece; por isso a stack roda uma **imagem
derivada**, construída de `deploy/wger/`:

| Arquivo | O que faz |
| --- | --- |
| `deploy/wger/Dockerfile` | parte de `docker.io/wger/server:2.7.0` e aplica o remendo; **o build falha** se o remendo não aplicar limpo |
| `deploy/wger/patch.py` | os dois pontos `# PERSONAL:` (modelo e serializer da série), listados em `deploy/wger/UPSTREAM_DIFF.md` |
| `deploy/wger/add-weight-text-column.sh` | grava o snapshot das rotinas e cria a coluna por SQL, dentro do container `db`; idempotente |
| `deploy/wger/add-weight-unit.sh` | grava o snapshot das rotinas e cria a unidade no catálogo; imprime o id; idempotente, não duplica |
| `deploy/wger/routine-snapshot.sql` | o snapshot das rotinas em `coach.routine_snapshot`, que os dois scripts gravam antes de escrever |

**Snapshot antes de escrever.** Como toda escrita no wger, os dois scripts gravam
antes a cópia das rotinas em `coach.routine_snapshot`: uma linha por rotina, com as
linhas dela (rotina, dias, slots, entradas e configurações de progressão), e o
motivo `deploy/wger/<script>: …`. O snapshot e a escrita vão numa transação só, com
o snapshot primeiro: se ele não for gravado (schema `coach` sem migrar, banco fora,
lock que não sai em 5 s), o script sai com erro, `ERRO: nada foi escrito no wger:
…`, e o wger fica como estava. O snapshot é gravado a cada execução, mesmo quando a
coluna ou a unidade já existem. Ele não substitui o backup: os dois são feitos.

O contrato que o app e o Coach usam:

- coluna `weight_text` em `manager_workoutlog`: texto de até 60 caracteres, anulável;
- unidade de carga de nome exato `texto` em `core_weightunit` (o id vem do banco:
  procure pelo nome, nunca fixe o número);
- série com carga em texto: `weight` nulo, `weight_unit` igual ao id da unidade
  `texto` e `weight_text` com 1 a 60 caracteres; em qualquer outra unidade,
  `weight_text` é nulo;
- a API aceita `weight_text` na escrita (REST e `upload-powersync-data`) e o devolve
  na leitura. Texto com mais de 60 caracteres é recusado: o REST responde 400; o
  `upload-powersync-data` responde **200** com
  `{"error": "Validation failed", "details": {"weight_text": [...]}}` e não grava.

Não existe migração do Django para essa coluna: ela vem do SQL, para não disputar
número de migração com o wger a cada versão. O `migrate` do pre-boot passa a avisar
que o app `manager` tem mudança sem migração; é esperado. **Nunca rode
`makemigrations`.**

### Ordem numa stack em uso

Os scripts rodam da raiz do repositório no notebook, com a stack de pé (o `coach`
healthy: o schema `coach` está migrado). Nenhum passo apaga nada: nem a coluna, nem
a unidade, nem séries, nem snapshots.

```bash
# 1. Backup antes de tudo (o mesmo do agendador; confira o envio no log)
docker compose exec backup backup.sh

# 2. Snapshot e coluna. O script grava o snapshot das rotinas em
#    coach.routine_snapshot e só então cria a coluna, na mesma transação.
#    Com a imagem original ainda no ar, a coluna nova não muda nada
#    (a imagem original não a lê nem a escreve)
sh deploy/wger/add-weight-text-column.sh
# stderr: snapshot gravado em coach.routine_snapshot: N linha(s)
# stdout: weight_text character varying(60) NULL
# Saiu com «ERRO: nada foi escrito no wger»? Pare: confira o coach e rode de novo.

# 3. Imagem derivada: construir e recriar os três serviços do wger
docker compose build web celery_worker celery_beat
docker compose up -d web celery_worker celery_beat
docker compose exec nginx nginx -s reload    # o nginx guarda o IP do web antigo

# 4. Snapshot e unidade «texto» (o mesmo snapshot antes, a mesma parada se falhar)
sh deploy/wger/add-weight-unit.sh texto

# 5. Os snapshots dos passos 2 e 4 estão no banco
docker compose exec -T db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT created_at, wger_routine_id, reason FROM coach.routine_snapshot
WHERE reason LIKE 'deploy/wger/%' ORDER BY created_at DESC LIMIT 10;
SQL
# O conteúdo, rotina por rotina (troque 12 pelo id da rotina): a cópia JSON da
# rotina, dos dias, dos slots, das entradas e das configurações de progressão
docker compose exec -T db sh -c 'exec psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT created_at, reason, content FROM coach.routine_snapshot
WHERE wger_routine_id = 12 AND reason LIKE 'deploy/wger/%'
ORDER BY created_at;
SQL

# 6. Conferência (abaixo)
```

A coluna vem antes da imagem: a imagem derivada lê `weight_text` em toda consulta de
séries, e sem a coluna essas consultas falham. O PowerSync segue no ar: a coluna
nova entra na publicação sem mexer nas regras de sincronização. Séries antigas só
chegam ao celular com o campo quando forem escritas de novo.

### Conferência

Os três comandos e a saída esperada de cada um:

Os dois scripts gravam de novo o snapshot das rotinas (stderr:
`snapshot gravado em coach.routine_snapshot: N linha(s)`), sem mudar nada no wger.

```bash
sh deploy/wger/add-weight-text-column.sh
# weight_text character varying(60) NULL

docker compose exec -T web grep -c "# PERSONAL:" wger/manager/models/log.py wger/manager/api/serializers.py
# wger/manager/models/log.py:1
# wger/manager/api/serializers.py:1

sh deploy/wger/add-weight-unit.sh texto
# 7          ← o mesmo id do passo 4 (o número varia de banco para banco)
```

O primeiro diz que a coluna existe com o tipo certo (e não muda nada ao rodar de
novo). O segundo, que o `web` em execução é a imagem derivada. O terceiro, que a
unidade existe uma vez só. Qualquer outra saída: pare e não habilite a carga em
texto no app.

Digitados no terminal do notebook, os três comandos funcionam como estão. Enviados
por SSH como um script (`ssh <usuario>@<fqdn> 'bash -s' < arquivo`), o segundo
precisa de `< /dev/null` no fim: com `-T`, o `docker compose exec` lê a entrada
padrão, consome o resto do script e os comandos seguintes não rodam, sem erro
nenhum (visto na aplicação de 18/11/2026).

### Voltar à imagem original

Se a imagem derivada der problema, volte os três serviços para a original e deixe
a coluna e a unidade onde estão. Antes, **suspenda o envio de carga em texto no
app**. No `compose.yaml`, em `web`, `celery_worker` e `celery_beat`, apague a linha
`build: ./deploy/wger` e troque a `image:` por `docker.io/wger/server:2.7.0`. Depois:

```bash
docker compose up -d web celery_worker celery_beat
docker compose exec nginx nginx -s reload
```

O que isso causa (medido no wger 2.7.0):

- a leitura da série deixa de trazer `weight_text`; o texto já gravado **continua no
  banco** e no backup;
- uma escrita que traga `weight_text` responde 200, mas o texto é **descartado em
  silêncio**: numa série existente o texto antigo fica como estava; numa série nova
  ele fica nulo. Texto enviado assim não volta mais;
- voltar à imagem derivada (passo 3 da ordem acima) faz a leitura mostrar de novo os
  textos que estavam no banco.

Não apague a coluna nem a unidade para «limpar» a volta.

### A cada atualização do wger

A prova da imagem derivada vale para a versão do `Dockerfile`. A cada versão nova
do wger, antes de subir no notebook:

1. Troque a versão no `FROM` de `deploy/wger/Dockerfile` e na tag `image:` dos
   serviços `web`, `celery_worker` e `celery_beat` do `compose.yaml`.
2. Reconstrua na máquina de origem: `docker compose build web`. Se o remendo não
   aplicar limpo, o build falha com `Contexto upstream diferente: <arquivo>; revisar
   o remendo.`; nesse caso, não suba: o remendo precisa de revisão (ticket novo).
3. Confira nas notas da versão se o wger passou a modelar `weight_text` ou trouxe
   uma migração que crie essa coluna. Se trouxe, não suba: a coluna já existe, e a
   migração tem de ser reconciliada antes. Confira também se mudaram as tabelas de
   rotina que o snapshot copia (`manager_routine`, `manager_day`, `manager_slot`,
   `manager_slotentry` e as `manager_*config`, em `deploy/wger/routine-snapshot.sql`):
   se mudaram, os scripts param sem escrever, e o snapshot precisa de revisão.
4. Rode o teste de contrato, que sobe uma stack isolada com a imagem nova, a coluna
   e a unidade (projeto Compose `wger-texto-teste`), confere que cada script grava
   no snapshot a rotina inteira e, num segundo projeto (`wger-texto-coluna-teste`,
   só o `db`, com os dados num `tmpfs` que começa vazio a cada execução), que o
   script cria a coluna num banco que ainda não a tem:

   ```bash
   COACH_TESTES_DOCKER=1 uv run pytest -q tests/deploy/test_wger_text_load.py
   ```

   Só com tudo verde, leve o código ao notebook e siga a §7.

## 8. Onde ficam os segredos

| O quê | Onde | No git? |
| --- | --- | --- |
| Todos os segredos da stack | `~/personal-server/.env` (gerado no notebook, permissão 600) | nunca |
| Perfil | `~/personal-server/profile.yaml` | nunca |
| Dados | volumes `postgres-data`, `media`, `static` do compose | — |
| Chave Z.ai | linha `ZAI_API_KEY` do `.env` (F0/F1) | nunca |
| `rclone.conf` do backup | caminho de `BACKUP_RCLONE_CONFIG`, montado só no serviço de backup (F1) | nunca |

O `.env.example` traz só os nomes, sem valores. Se um segredo vazar para a máquina de
origem, gere tudo de novo no notebook (apague o `.env` e repita o passo 2) — as senhas
de banco mudam junto, e o Postgres só recria os usuários num volume novo, então
`docker compose down -v` antes do próximo `up` (isso apaga dados; em produção, prefira
trocar a senha com `ALTER USER` e atualizar o `.env`).
