# Conferência de sincronização do wger

Execute a partir da raiz do repositório, com as dependências de `uv sync`:

```powershell
# Carregue a senha da conta de prova no ambiente, sem passá-la na linha de comando.
# COACH_WGER_URL e COACH_WGER_USER também podem substituir --url e --user.
uv run python -m tools.sync_check --url http://127.0.0.1:18081 --user atleta `
  --since 2026-11-08T00:00:00-03:00 --until 2026-11-09T00:00:00-03:00
$LASTEXITCODE
```

`COACH_WGER_PASSWORD` deve estar no ambiente. O programa não carrega `.env`
automaticamente. Autentica **como o usuário informado**: a API do wger limita
as sessões e os logs à conta autenticada. Não aceita id de outro usuário como
filtro e não requer conta administrativa. Login/renovação usam o gateway
existente; os recursos de treino são acessados somente por GET.

O JSON de saída lista `sessions`, `logs` e `issues`. O intervalo é
**início incluído, fim excluído**, comparado por instante, com fuso obrigatório.
Sessões usam `datetime_start`; logs usam `date`, independentemente da data da
sessão vinculada. Amplie o período se o treino atravessar a meia-noite.
Todas as páginas dos dois endpoints são lidas antes do filtro local; isso
evita depender de filtros que o servidor possa ignorar. Aguarde o sync
estabilizar: se a contagem mudar ou uma página vier incompleta, a conferência
falha e precisa ser repetida.

| Código de saída | Significado |
| --- | --- |
| 0 | Nenhum dos problemas procurados nos registros encontrados |
| 1 | Há duplicata ou log sem os vínculos obrigatórios |
| 2 | Argumentos, configuração, autenticação, rede ou resposta inválidos; conferência inconclusiva |

| `issues[].code` | Critério |
| --- | --- |
| `duplicate_session_id` | Mesmo UUID em mais de um registro |
| `duplicate_session_start` | Mesmo instante de início, mesmo que os offsets sejam diferentes |
| `orphan_log` | `routine`, `slot_entry` ou `iteration` ausente/nulo; `fields` lista quais |
| `duplicate_log_id` | Mesmo UUID em mais de um registro |
| `duplicate_log_event` | Mesmo instante, sessão, rotina, entrada, iteração e exercício, com UUIDs iguais ou diferentes |

Uma duplicata de evento é um **indício para inspeção**, não motivo para apagar
dados. Séries em instantes diferentes e lados em entradas diferentes não
colidem. O detector não compara apenas peso/repetições: duas séries iguais
são legítimas. Alterações de conteúdo em UUID repetida continuam sendo acusadas.

**Saída zero não prova que o treino chegou.** Confira também a quantidade
esperada de sessões/logs, os UUIDs anotados e os valores de cada série. Uma
conta vazia retorna zero; perdas totais, vínculo apontando para outra rotina
existente, divergência de valores e conflitos resolvidos por sobrescrita não
são validados por esta ferramenta. O JSON pode conter notas do usuário:
guarde-o localmente e não o publique nem o envie ao LLM.

Os testes usam as respostas reais do T-008 em `tests/fixtures/wger/`, com
variações controladas de defeitos e paginação, interceptadas pelo respx:

```powershell
uv run pytest -q tests/tools/test_sync_check.py
```
