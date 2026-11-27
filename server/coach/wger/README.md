# Gateway do wger

Único código do Coach que fala com a API do wger 2.7. O wger não tem desfazer
e apaga em cascata (rotina → dias → slots → entradas → configs → sessões →
logs), então duas regras do produto viram estrutura aqui:

- **Nunca apagar.** Não existe método que apague. O `GuardedTransport` recusa,
  com `WgerWriteRefused` e antes de sair para a rede, todo DELETE, todo PUT,
  PATCH fora de `/api/v2/routine/{id}/`, métodos fora de GET/HEAD/OPTIONS/POST/PATCH
  e cabeçalhos de sobrescrita de método.
- **Snapshot antes de escrever.** Só se escreve numa `WriteSession`, e ela só
  nasce de `WgerClient.begin_write`, que antes lê a estrutura completa de cada
  rotina afetada e grava o snapshot em `coach.routine_snapshot`.

## Uso

```python
from coach.db.session import build_engine, build_session_factory
from coach.wger import (
    ConfigKind, DayCreate, IterationConfigCreate, RoutineCreate,
    SlotCreate, SlotEntryCreate, SqlSnapshotRepository, WgerClient,
)

snapshots = SqlSnapshotRepository(build_session_factory(build_engine()))
with WgerClient.from_settings(snapshots=snapshots) as wger:
    atual = wger.get_routine_structure(7)          # leitura livre
    agachamento = wger.exercise_id("a2f5b6ef-b780-49c0-8d96-fdaff23e27ce")

    with wger.begin_write("mesociclo 2 aprovado", [7], plan_version_id=versao) as sessao:
        rotina = sessao.create_routine(RoutineCreate(name="Mesociclo 2", start=..., end=...))
        dia = sessao.create_day(DayCreate(routine=rotina.id, order=1, name="Força A"))
        slot = sessao.create_slot(SlotCreate(day=dia.id, order=1))
        entrada = sessao.create_slot_entry(
            SlotEntryCreate(slot=slot.id, exercise=agachamento, order=1)
        )
        sessao.create_config(
            ConfigKind.SETS, IterationConfigCreate(slot_entry=entrada.id, iteration=1, value=4)
        )
```

- `begin_write(motivo, rotinas_afetadas)`: um snapshot por rotina afetada, com
  o `GET /routine/{id}/structure/` inteiro; sem rotina afetada, um registro
  vazio com o motivo. Se a leitura ou a gravação falhar, a exceção sobe e não
  há sessão.
- A sessão cria rotina, dia, slot, entrada e config, e **só pendura um filho em
  pai criado nela**. `update_routine` muda nome e datas **só de rotina criada
  nela**; mudar o plano é criar outra rotina.
- Da rotina anterior, só o fim pode ser antecipado (T-190; `docs/spec.md` ›
  «Modelo de dados», rev. 50), com `end_routine_early(rotina, fim)`. Ela manda
  um `PATCH /routine/{id}/` só com `end` e só aceita rotina que está no snapshot
  desta sessão, com o fim novo anterior ao fim atual e não anterior ao início
  dela (os dois lidos do snapshot; depois de uma antecipação, vale o fim novo).
  Rotina fora do snapshot (incluída a criada na sessão), fim igual ou posterior,
  fim antes do início e sessão fechada são `WgerWriteRefused` antes da rede, em
  PT-BR. Também é recusada a sessão com o período superado: o cliente conta as
  antecipações de cada rotina, e a sessão aberta antes de outra antecipação
  dela pelo mesmo cliente — ou a que mandou uma antecipação que ficou sem
  resposta — não antecipa mais; abre-se uma sessão nova, que grava o snapshot
  de novo. Essa guarda cobre o caso sequencial e não coordena threads: o
  isolamento entre aprovações é do lock do aprovar (`store.lock()`, um
  `pg_try_advisory_lock` no Postgres que serializa aprovar e rejeitar entre
  processos), o único caminho até `end_routine_early`; duas sessões sobre a
  mesma rotina ao mesmo tempo não acontecem no produto.
  `snapshot_period(rotina)` devolve o início e o fim como o snapshot da sessão
  os gravou, para quem precisa dizer como voltar. Nome, início, dias, slots e
  entradas nunca mudam: o `update_routine` segue recusando a rotina que a
  sessão não criou.
- Os números que chegam aqui já passaram pelo validador (schema → catálogo →
  regras do motor). O gateway confere só os limites do wger (nome com até 25
  caracteres, `end >= start`).
- `exercise_id(uuid)`: a API não filtra exercício por UUID, então o cliente
  baixa o catálogo (`/exercise/?limit=1000`), monta o mapa UUID → id local e o
  guarda enquanto viver; uma UUID que falta força uma releitura, e depois
  `WgerNotFound`.
- `list_sessions(routine_id)` e `list_logs(routine_id)`: as leituras do
  progresso (T-071), só GET. O wger 2.7 aplica `?routine=` de verdade
  (FilterSet oficial) e o filtro **esconde os órfãos** (`routine` vazia) que o
  resumo precisa contar. Por isso `list_logs` são duas leituras: os
  vinculados por `?routine=` e, para cada sessão da rotina, os órfãos por
  `?session=` — órfão de sessão de outra rotina não entra. As sessões ainda
  são re-filtradas no cliente, porque a spike T-008 viu a API ignorar
  `?uuid=` em `/exercise/`: melhor conferir de novo do que confiar.
- `list_measurement_categories()` e `list_measurements(category_id)`: as
  leituras das medições (T-114), só GET — o check-in e o fechamento que o app
  grava em quatro categorias próprias (SPEC-005). A medição sai com
  `?category=` e `ordering=date`; o que o `extra_data` carrega (chave
  `personal`, momento, região) é conferido em `coach/wellness/`, não aqui.

## Autenticação

JWT do allauth headless do wger 2.7, com refresh rotativo: login em
`/allauth/app/v1/auth/login`, refresh em `/allauth/app/v1/tokens/refresh` (cada
refresh devolve um par novo e invalida o anterior). Um 401 renova o token e
repete a requisição uma vez; refresh recusado vira no máximo um login novo,
porque o AXES do wger bloqueia o IP depois de 30 logins falhos.

| Variável | Para quê |
| --- | --- |
| `COACH_WGER_URL` | Endereço do wger (ex.: `http://web:8000` na stack) |
| `COACH_WGER_USER` | Usuário do wger do atleta |
| `COACH_WGER_PASSWORD` | Senha desse usuário; só no `.env` do notebook |

## Erros

| Exceção | Quando |
| --- | --- |
| `WgerWriteRefused` | O gateway recusou a escrita, sempre antes da rede |
| `WgerAuthError` | Login ou refresh recusados, 401 persistente, 403 |
| `WgerNotFound` | 404, ou UUID de exercício fora do catálogo |
| `WgerValidationError` | 400; `body` traz os erros por campo |
| `WgerUnavailable` | O wger não respondeu |
| `WgerError` | Base de todas; outros status HTTP |

## Testes

```bash
uv run pytest -q tests/wger
```

Os unitários usam respx com as respostas gravadas em `tests/fixtures/wger/`.
O contrato (`tests/wger/test_contract.py`, `@pytest.mark.docker`) roda contra o
wger da stack e um Postgres de teste: suba a stack (`docs/DEPLOY.md`), crie um
usuário de teste e exporte as três variáveis acima. Sem elas, o teste pula com
o motivo. Cada execução cria uma rotina nova no wger; nada é apagado.
