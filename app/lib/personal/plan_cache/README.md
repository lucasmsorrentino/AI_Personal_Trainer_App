# `plan_cache/` · plano da rotina no aparelho (RF-01, RF-02)

O app wger 2.1.2 busca a estrutura da rotina e as sequências calculadas por REST
(`/routine/{id}/structure/`, `/date-sequence-display/`, `/date-sequence-gym/`) e as guarda só em memória.
Quando o processo morre sem rede, a rotina volta desabilitada na aba Workout e o treino não continua.
Este módulo guarda essas três respostas no aparelho e as devolve quando não há rede.

## O que cada arquivo faz

- **`plan_cache.dart`**
  - `PlanCache.store` grava as três respostas cruas, com `fetched_at` e `valid_until`.
  - `PlanCache.load` devolve a `Routine` hidratada, ou `null` se a cópia faltar, estiver corrompida ou vencida.
    Nenhum dos dois lança exceção.
  - `FilePlanCacheStore` guarda um arquivo por rotina em
    `<application support>/personal_plan_cache/routine_<id>.json`, com escrita atômica (`.tmp` + rename).
- **`offline_reopen.dart`**
  - `PlanCacheRestorer` procura no cache, uma vez por rotina e em segundo plano, as rotinas que o PowerSync
    entrega sem estrutura.
  - `PlanNotDownloadedWarning` e `shouldWarnPlanNotDownloaded` cuidam do aviso na lista de rotinas e no
    dashboard; o texto vem do l10n (`planNotDownloadedWarning`).

## Validade

A cópia vale pela **semana corrente e a próxima**, de segunda a domingo no fuso `America/Sao_Paulo`. O fim é
exclusivo: a segunda-feira às 00:00, duas semanas depois da segunda da semana corrente. Exemplo: um plano baixado
no domingo, 08/11/2026, vale até 15/11 às 23:59:59. Um baixado na segunda, 09/11, vale até 22/11.

Cada hidratação com rede regrava a cópia e renova a validade — inclusive a renovação em segundo plano
que o app faz ao abrir, descrita abaixo. Uma cópia vencida não é usada e fica no disco até
ser regravada. O wger nunca é tocado: o cache é só leitura local.

```json
{
  "format": 1,
  "routine": 37,
  "fetched_at": "2026-11-08T12:00:00.000-0300",
  "valid_until": "2026-11-16T00:00:00.000-0300",
  "structure": { "…": "resposta de /routine/37/structure/" },
  "date_sequence_display": [ "…" ],
  "date_sequence_gym": [ "…" ]
}
```

## Onde se encaixa no upstream

Os pontos estão marcados com `// PERSONAL: T-013` e `// PERSONAL: T-048` e listados no [`UPSTREAM_DIFF.md`](../../../UPSTREAM_DIFF.md).

| Ponto | Comportamento |
| --- | --- |
| `RoutinesRepository.fetchAndSetRoutineFullServer` | Ao hidratar com rede, grava a cópia. Num erro de rede (`isNetworkError`), devolve a cópia válida. Qualquer outro erro, ou a falta de cópia, propaga como antes. |
| `RoutinesRiverpod.build` | A cada emissão do PowerSync, procura no cache as rotinas sem estrutura e junta o plano à rotina, salvo se a cópia do servidor chegou antes. A busca não bloqueia o stream. |
| `RoutinesRiverpod._applyCachedPlan` | Depois de restaurar uma cópia, com rede renova o plano em segundo plano: refaz a busca online — o que regrava a cópia com a validade nova — e sobrepõe a rotina, sem travar a tela. Sem rede, a cópia restaurada segue como está. |
| `RoutinesList` | Sem rede e sem cópia válida da rotina atual, mostra «Plano desta semana não baixado. Abra o app com internet antes de ir à academia.» acima da lista. O aviso não bloqueia nada. |
| `DashboardRoutineWidget` | O mesmo aviso da lista, acima do cartão de rotinas do dashboard: sem rede e sem cópia válida da rotina atual mostra o aviso; com cache válido, a rotina chega hidratada e não há aviso. |

Os vínculos dos logs (`routine`, `slot_entry`, `iteration`) vêm das mesmas respostas do servidor. Por isso o
treino retomado do cache gera logs com os mesmos ids de antes.

## Limites conhecidos

- Com rede, abrir o app renova em segundo plano a cópia restaurada (o card do dashboard não precisa buscar a
  estrutura de novo). Abrindo offline, a cópia restaurada é usada como está, com a validade do dia em que foi
  baixada; a renovação só acontece na próxima abertura com rede. Pela regra do projeto, mudar um plano cria uma
  rotina nova, então a estrutura de uma rotina não muda depois de criada.
- Logo depois de um cold start sem rede, o aviso pode piscar por alguns milissegundos, enquanto o arquivo é lido.

## Testes

`test/personal/plan_cache/plan_cache_test.dart` cobre a gravação, a validade, a leitura sem rede por uma
instância nova e a sobrevivência do arquivo ao processo. `offline_reopen_test.dart` cobre a lista de rotinas
offline, com e sem cache. `plan_renewal_test.dart` cobre a renovação com rede (cópia de 13 dias regravada ao
abrir o app, sem travar a tela), os dois ramos de `_applyCachedPlan` (cópia do servidor chegou antes; rotina
ainda fora do estado) e que offline nada é buscado ou regravado.

```sh
flutter test --timeout 120s test/personal/plan_cache
```
