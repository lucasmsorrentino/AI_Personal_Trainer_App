# Fixtures do wger 2.7 — respostas reais da API de rotinas

Respostas **reais** do wger 2.7.0 (stack do T-004, rodando em Docker neste PC),
gravadas pelo script `spikes/wger_rotinas/spike.py` (T-008). São a base dos
testes de contrato do mapeamento (T-024) e do gateway (T-025, `tests/wger/`): um arquivo por
recurso, nomes estáveis.

| Arquivo | Origem |
| --- | --- |
| `routine.json` | POST `/api/v2/routine/` (mesociclo de prova de 4 semanas) |
| `routine-structure.json` | GET `/api/v2/routine/{id}/structure/` — estrutura completa para o snapshot |
| `routine-date-sequence.json` | GET `/api/v2/routine/{id}/date-sequence-display/` — calendário com iterações e placeholders do `fit_in_week` |
| `day-treino.json` / `day-descanso.json` | POST `/api/v2/day/` (`is_rest` no de descanso) |
| `slot-superset.json` / `slot-unico.json` | POST `/api/v2/slot/` (o superset recebe duas entradas) |
| `slot-entry-*.json` | POST `/api/v2/slot-entry/` (a da prancha usa `repetition_unit=3`, Seconds) |
| `sets-config.json`, `repetitions-config.json`, `max-repetitions-config.json`, `rir-config.json`, `rest-config.json` | POST nos endpoints de config por iteração. A config da recalibração (semana 4, metade das séries) não tem arquivo próprio: está em `routine-structure.json`, no `set_nr_configs` da entrada do agachamento (`iteration: 4`) |
| `workoutsession.json` | GET `/api/v2/workoutsession/{id}/` — `datetime_start`/`datetime_end` com offset `-03:00` |
| `workoutlog-vinculado.json` | POST `/api/v2/workoutlog/` com `routine`, `slot_entry`, `iteration` e `session` |
| `workoutlog-orfao.json` | POST sem os vínculos — repare: o wger amarra a uma sessão avulsa (`assign_session`), mas `routine`/`slot_entry`/`iteration` voltam null e o log some das estatísticas da rotina |
| `routine-stats.json` | GET `/api/v2/routine/{id}/stats/` — volume/séries/intensidade por iteração/semana/dia/mesociclo (só o log vinculado entra) |
| `user-statistics.json` | GET `/api/v2/user-statistics/` |
| `exercise-agachamento.json` | id local + UUID do exercício usado no spike (`Squats`, tradução en) |
| `measurement-category.json` | GET `/api/v2/measurement-category/` — categorias de medição (id UUID), gravadas pelo spike das medições (T-102, `spikes/medicoes_canal/`) |
| `measurement.json` | GET `/api/v2/measurement/?category=…` — medições com `extra_data`; as chaves são as da sonda do spike, não as do contrato do app (SPEC-005, T-114) |

Nenhum arquivo contém token, usuário, senha ou dado pessoal — o script aborta a
gravação se algum desses aparecer no conteúdo.

## Regravar

1. Suba a stack do wger (compose do T-004; ver `docs/DEPLOY.md`). No PC local,
   com os volumes do projeto `server-t-004`:

   ```bash
   docker compose -p server-t-004 --env-file .env up -d --wait web db cache nginx
   ```

   O wger responde em `http://127.0.0.1:$WGER_HTTP_PORT` (`18081` no `.env`
   local). Ajuste com `--url`/`WGER_URL` se precisar.

2. Crie um usuário de teste (local e descartável):

   ```bash
   docker compose -p server-t-004 exec -T \
     -e DJANGO_SUPERUSER_USERNAME=spike \
     -e DJANGO_SUPERUSER_EMAIL=spike@localhost \
     -e DJANGO_SUPERUSER_PASSWORD=<senha local> \
     web python3 manage.py createsuperuser --noinput
   ```

3. Rode o script (ele grava este diretório):

   ```bash
   WGER_USER=spike WGER_PASSWORD=<senha local> PYTHONUTF8=1 \
     uv run spikes/wger_rotinas/spike.py
   ```

Cada regravação cria uma **rotina nova** no wger (nunca apaga nada, por regra do
produto) — os ids mudam entre gravações, os nomes de arquivo e o shape não.
