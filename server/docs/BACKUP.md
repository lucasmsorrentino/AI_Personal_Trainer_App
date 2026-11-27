# Backup e restauração

Backup diário do banco inteiro (schemas `public`, `powersync` e `coach`), cifrado com
`age` e enviado por `rclone` para uma pasta fora de casa (P-12), com retenção de 30 dias
e teste mensal de restauração. Tudo mora no serviço `backup` do `compose.yaml`
(imagem `backup/Dockerfile`); nenhum provedor é fixo no código — o destino é o remote
do rclone que estiver no `.env`.

## Como funciona

| Peça | O que faz |
| --- | --- |
| `backup/scheduler.sh` | fica no ar (`restart: unless-stopped`) e dispara o `backup.sh` todo dia às **02:00** no fuso do projeto (`America/Sao_Paulo`). No **dia 1º do mês**, depois do backup, roda o `restore_test.sh` se a chave privada estiver montada; sem a chave, avisa no ntfy para o teste não sumir em silêncio. |
| `backup/backup.sh` | `pg_dump` do banco inteiro → valida o dump com `pg_restore --list` → cifra com `age -r $BACKUP_AGE_RECIPIENT` → envia com `rclone` para `$BACKUP_RCLONE_REMOTE` → apaga do remoto o que tem mais de 30 dias (`rclone delete --min-age 30d --include '*.dump.age' --drive-use-trash=false`). O dump em claro só existe num diretório temporário do container, removido no fim (mesmo em falha). O nome do arquivo leva a data: `wger-AAAA-MM-DD_HHMM.dump.age`. |
| `backup/restore_test.sh` | baixa o **último** backup do remoto, decifra com a chave privada (montada só para isso), restaura num Postgres temporário dentro do próprio container e confere as contagens mínimas: `public.manager_routine`, `public.manager_workoutlog` e `coach.plan_version`. Qualquer falha encerra com erro e avisa no ntfy. |
| `docs/BACKUP.md` | este arquivo. |

Aviso de falha: se `NTFY_URL` estiver definido no `.env`, falhas de backup e do teste de
restauração (e o dia 1º sem chave montada) viram uma mensagem no seu tópico do
[ntfy](https://ntfy.sh). Sem `NTFY_URL`, os erros ficam só nos logs do container.

Retenção é a **única deleção do projeto**, e só vale no remoto de backup — nunca no banco
nem no wger. No Google Drive, `--drive-use-trash=false` faz a deleção não passar pela
lixeira do provedor; em outros remotos o rclone ignora a bandeira.

## Configuração (uma vez por máquina)

### 1. Remoto do rclone no Google Drive (P-18)

O `rclone.conf` do notebook **não pode** ser criado dentro do servidor: a autorização do
Google abre um navegador. O remote chama-se `gdrive` e usa o **escopo `drive.file`** (P-18):
o rclone só enxerga o que ele mesmo criou no Drive — mais estreito que o escopo `drive`
inteiro e dispensa `root_folder_id`.

- No notebook, com o **usuário de lá** (sem sudo), crie o remote com o rclone da própria
  imagem de backup (versão fixada): `rclone config`, remote `gdrive`, tipo `drive`,
  **escopo `drive.file`**, sem `root_folder_id`. O arquivo fica em
  `/home/<usuario>/.config/rclone/rclone.conf`.
- A autorização abre no navegador de outra máquina. No PC Windows, com o rclone de lá:

  ```bash
  rclone authorize "drive" "eyJzY29wZSI6ImRyaXZlLmZpbGUifQ"
  ```

  (a string é o escopo `drive.file` em JSON). Cole o token de volta onde o rclone do
  notebook pede.

> [!WARNING]
> **Armadilha do lado Windows:** o `rclone authorize` recebe a resposta do Google numa
> porta local (53682). O Windows reserva faixas de porta para o winnat e a 53682 pode
> estar dentro de uma delas (no Lucas, era 53597–53696): o navegador abre, a página
> responde, mas o rclone nunca recebe o token. Como administrador no PowerShell:
> `net stop winnat`, repita o `rclone authorize`, `net start winnat`.

A pasta do backup **não** precisa ser criada à mão no Drive: com `drive.file`, uma pasta
criada pela web é invisível para o rclone (ele só vê o que criou), e o primeiro envio já
cria a dele. Depois, no `.env` do notebook:

```bash
BACKUP_RCLONE_REMOTE=gdrive:personal-backup
BACKUP_RCLONE_CONFIG=/home/<usuario>/.config/rclone/rclone.conf
```

> [!NOTE]
> **Permissão do `rclone.conf`:** o rclone grava o arquivo com `600` e dono do usuário,
> mas o contêiner de backup roda como uid 100 (`backup`) e não consegue ler. Faça
> `chmod 644` no arquivo: quem protege é o host — `~/.config` é `700` e
> `/home/<usuario>` é `750`. O mesmo vale para a chave `age.key` (seção 3): ela fica
> com `644` no dia a dia, não só no teste.

O `rclone.conf` é montado **somente** no serviço `backup`, como somente leitura. Na
renovação do token, o rclone pode avisar que não conseguiu gravar o token novo (montagem
em modo leitura): se o backup terminar com saída 0, anote o aviso e siga — e não troque o
modo da montagem sem passar pelo arquiteto. Trocar de provedor (Dropbox, S3, Oracle…) é
trocar o remote no `.env` — nada no código muda.

### 2. Par de chaves `age`

A chave privada tem de **sobreviver à geração**: nunca grave dentro de um container
descartável (o `--rm` leva o `/tmp` embora junto com a chave). Duas formas servem:

```bash
# forma A: a chave sai impressa no terminal — copie e guarde no gerenciador de senhas
docker compose run --rm --entrypoint age-keygen backup

# forma B: a chave é gravada numa pasta do host montada no container (ex.: o pendrive)
docker compose run --rm -v /caminho/do/pendrive:/chaves --entrypoint age-keygen \
    backup -o /chaves/age.key
```

- **Pública** (a linha que começa com `age1…` — `# public key:` na saída, ou `Public key:`
  no stderr quando usa `-o`): vai para o `.env` em `BACKUP_AGE_RECIPIENT`. É ela que
  cifra; pode ficar onde quiser.
- **Privada** (o arquivo `age.key` inteiro): mora no notebook em `backup/keys/age.key`
  para o teste mensal automático (seção abaixo) e **uma cópia fica fora do notebook**
  (pendrive ou gerenciador de senhas) — sem ela, os backups do Drive ficam ilegíveis se
  o notebook morrer. Perdeu todas as cópias = perdeu os backups.

### 3. Chave privada para o teste mensal

A pasta `backup/keys/` (default; ajuste com `BACKUP_AGE_KEY_DIR` no `.env`) é montada no
serviço. O teste mensal automático roda **só** quando encontra `age.key` ali. O padrão é
a chave morar no notebook, para o teste rodar sozinho (decisão do Lucas, 09/11/2026):

- copie a chave para `backup/keys/age.key` e rode `chmod 644 backup/keys/age.key`: o
  contêiner roda como uid 100 e precisa ler. A pasta fica protegida pelo `~` do dono
  (quem tem o notebook já tem o banco aberto) e a criptografia protege a cópia no Drive;
  o `.gitignore` local garante que ela nunca entra no git;
- **uma cópia tem de existir fora do notebook** (gerenciador de senhas ou pendrive, da
  geração da seção acima): sem ela, os backups do Drive ficam ilegíveis se o notebook
  morrer;
- quem prefere não deixar a chave no notebook a tira dali: o teste mensal vira manual —
  `docker compose exec backup restore_test.sh` fora de hora, com a chave no lugar que
  `BACKUP_AGE_KEY_DIR` apontar (ex.: pendrive montado).

## Restaurar à mão

Restaurar substitui o banco atual: pare os serviços que gravam antes
(`docker compose stop web powersync coach celery_worker celery_beat`), guarde o volume
atual (`postgres-data`) e só siga depois.

```bash
# 1. baixe o backup desejado do remoto para a máquina
rclone copy nome-do-remote:personal-backup/wger-2026-11-08_0200.dump.age /tmp/ \
    --config "$BACKUP_RCLONE_CONFIG"

# 2. decifre com a chave privada (sua cópia, do notebook ou de fora dele)
age -d -i /caminho/para/age.key -o /tmp/wger.dump /tmp/wger-2026-11-08_0200.dump.age

# 3. restaure no banco da stack
docker compose exec -T db pg_restore -U "$POSTGRES_USER" --clean --if-exists \
    --no-owner --no-privileges --dbname "$POSTGRES_DB" < /tmp/wger.dump

# 4. suba tudo de novo e confira
docker compose start web powersync coach celery_worker celery_beat
docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -c 'SELECT count(*) FROM public.manager_routine'
```

O passo 3 aceita as opções que a sua situação pedir (`--clean` derruba os objetos antes
de recriar). Para validar um backup sem restaurar na stack, `restore_test.sh` faz o ciclo
completo num Postgres temporário isolado.

## Variáveis do `.env`

| Nome | Papel |
| --- | --- |
| `BACKUP_AGE_RECIPIENT` | chave pública `age1…` que cifra o dump (obrigatória) |
| `BACKUP_RCLONE_REMOTE` | remote:caminho do destino (obrigatória; ex.: `nome-do-remote:personal-backup`) |
| `BACKUP_RCLONE_CONFIG` | caminho do `rclone.conf` no notebook; montado só no serviço de backup (obrigatória) |
| `NTFY_URL` | tópico do ntfy para falhas (opcional) |
| `BACKUP_AGE_KEY_DIR` | pasta da chave privada no host (opcional; default `./backup/keys`) |
| `BACKUP_HORA` | hora do disparo diário (opcional; default `02:00`) |
| `BACKUP_RETENTION_DAYS` | dias de retenção no remoto (opcional; default `30`) |

`POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB` já existem no `.env` da stack e são
os mesmos usados pelo dump.
