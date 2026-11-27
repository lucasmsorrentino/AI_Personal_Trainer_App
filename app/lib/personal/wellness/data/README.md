# wellness/data · check-in e fechamento como medições do wger

Camada de dados do check-in pré-treino (RF-07) e do fechamento da sessão (RF-08). Os dois viram
**medições do wger**: o app grava no banco local pelo `MeasurementRepository` e o PowerSync leva ao
servidor quando há rede. O serviço Coach lê depois, pela API do wger. Este módulo não tem SQL próprio nem
chama a rede.

## Uso

```dart
final wellness = WellnessRepository(measurementRepository, userId: dbOwnerUserId);

await wellness.saveCheckIn(
  const CheckIn(sleep: 4, energy: 3, pains: []), // pains vazio = «sem dor»
  at: DateTime.now(),
  routineId: routine.id,
  dayId: day.id,
);
await wellness.saveClosing(const Closing(effort: 8, pains: [pain]), at: ..., routineId: ..., dayId: ...);
```

- `userId` é o mesmo que o importador de saúde usa nas categorias dele (`dbOwnerUserId`).
- Campo nulo é «não respondido»: não grava nada e não mexe no que já estava salvo para ele. `pains` nulo é
  «não respondido»; lista vazia é «sem dor».
- Valor fora da faixa (sono e energia de 1 a 5, esforço de 0 a 10, intensidade da dor de 1 a 10, nota de
  até 100 caracteres) lança `ArgumentError` antes de gravar qualquer coisa.
- Salvar de novo o mesmo check-in (mesma rotina, mesmo dia, mesma data local) **substitui**: a medição que
  existe é alterada no lugar (`updateLocalDrift`, vira `PATCH`), a nova entra (`addLocalDrift`, vira `PUT`)
  e a que sobrou sai (`deleteLocalDrift`). Nunca se apaga e insere de novo o mesmo id: o servidor ignora uma
  segunda criação do mesmo id. A alteração grava o `extra_data` inteiro, então uma dor que perde a região
  fica sem `region` e sem `side`. A categoria é gravada antes da primeira medição que a usa.

## O formato

É **contrato com o Coach**: o leitor de lá é escrito contra a mesma tabela.

Categorias do tipo livre (`MetricType.custom`), criadas pelo app no primeiro uso:

| Chave | Nome da categoria | Unidade | Valor | Momento |
| --- | --- | --- | --- | --- |
| `sleep` | `Check-in: sono` | `1–5` | 1 a 5, inteiro | antes do treino |
| `energy` | `Check-in: energia` | `1–5` | 1 a 5, inteiro | antes do treino |
| `pain` | `Dor` | `0–10` | 0 a 10, inteiro | antes e depois |
| `effort` | `Esforço da sessão` | `0–10` | 0 a 10, inteiro | depois do treino |

- **Id da categoria:** UUID v5 com o espaço de nomes `7d3c2a10-5b64-5e1f-8a92-3c4d5e6f7a81` e o nome
  `<userId>:personal:<chave>`. Assim reinstalar o app não cria a categoria duas vezes.
- **Id da medição:** UUID v5 com o mesmo espaço de nomes e o nome
  `<userId>:<chave>:<momento>:<rotina>:<dia>:<data local AAAA-MM-DD>:<índice>`. O índice é 0, salvo nas
  dores, em que conta a partir de 0. Salvar de novo o mesmo check-in **substitui**, não duplica.
- **Campos da medição:** `value` (o número), `date` (o instante dado), `source` = `user`, `notes` (o texto
  curto da dor, ou vazio) e `extra_data`:
  - sempre: `{"personal": 1, "moment": "pre" | "post", "routine": <id>, "day": <id>}`;
  - na dor com região: mais `"region"` (uma de `pescoco`, `ombro`, `cotovelo`, `punho_mao`,
    `coluna_toracica`, `coluna_lombar`, `quadril`, `joelho`, `tornozelo_pe`) e `"side"` (`esquerdo`,
    `direito` ou `ambos`).
- **Sem dor** é uma medição de `Dor` com valor 0, sem região. **Não respondido** não grava nada.

## Arquivos

- `wellness_models.dart`: `BodyRegion`, `BodySide`, `Pain`, `CheckIn`, `Closing`.
- `wellness_repository.dart`: `WellnessRepository`.

Testes em `test/personal/wellness/data/`.
