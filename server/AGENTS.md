# Regras para agentes de código

Spec normativa do projeto: [`docs/spec.md`](docs/spec.md). Leia por âncora: busque a seção citada no ticket, não o arquivo inteiro.

## Regras do produto

- **wger: nunca apagar.** Nenhuma rotina, dia, slot, entrada ou sessão é apagada. Mudar um plano é criar uma versão nova; antes de qualquer escrita no wger, grave o snapshot da rotina em `coach.routine_snapshot`.
- **Todo `WorkoutLog` leva `routine`, `slot_entry` e `iteration`.** Sem eles o log some das estatísticas.
- **Nenhum número vindo do LLM chega ao wger sem passar pelo validador** (schema → catálogo → regras do motor).
- **Nomes de modelo só no YAML do LiteLLM** (`config/litellm.yaml`). O código pede o alias da tarefa (`planner`, `chat`, `report`), nunca o nome do modelo.
- **Segredos nunca no git.** `.env` fora do git; chaves de API só no notebook; o `.env.example` traz só os nomes.
- **Privacidade:** o LLM recebe faixa etária, perfil de treino, agregados, o check-in e o fechamento de cada treino (sono, energia, esforço e dores) e os textos livres que a pessoa escreve (perfil, feedback da sessão e carga em texto); nunca nome, e-mail ou id.

## Upstream

- Código upstream só muda em pontos marcados com `// PERSONAL:` (`# PERSONAL:` onde o comentário for outro) e listados em `UPSTREAM_DIFF.md`, no mesmo commit que cria o ponto.
- O que for genérico (ex.: cronômetro regressivo) vira candidato a PR upstream.

## Só o essencial vai ao GitHub

Todo arquivo novo é de um de dois tipos:

- **produto:** código, testes e fixtures, documentação de uso;
- **processo:** spec, relatórios e scripts de spike, rascunhos, resultados intermediários.

O processo fica só nestes caminhos e nunca é publicado: `docs/spec.md`, `docs/img/`, `docs/specs/`, `docs/spikes/`, `spikes/`, `evals/resultados/` e `tools/publicar/`.

## Convenções

- Identificadores e código em inglês; textos ao usuário, prompts e documentação em PT-BR.
- Unidades em kg; fuso `America/Sao_Paulo`, datas sempre com fuso.
- Python 3.12+, uv, Pydantic v2, ruff, mypy. O pacote é `coach/`; os testes espelham em `tests/<área>/`, sem `__init__.py` (pytest em modo `importlib`).
- Teste que precisa de Docker leva `@pytest.mark.docker`; sem Docker, pula com motivo. Teste que precisa de rede leva `@pytest.mark.rede`.
- Commits: `test(T-NNN): …`, `feat(T-NNN): …`, `fix(T-NNN): …`, `docs(T-NNN): …`, em português.

## Comandos

```bash
uv sync             # dependências
uv run pytest -q    # testes
uv run ruff check . # lint
uv run mypy coach   # tipos
```
