# CLAUDE.md · regras do projeto para agentes

Fork de [`wger-project/flutter`](https://github.com/wger-project/flutter) a partir da tag `2.1.2` (AGPL-3.0),
branch `personal/main`. Código novo mora em `lib/personal/`, testes em `test/personal/`; todo o resto é
upstream. O remoto `upstream` aponta para o wger; pontos onde o código upstream foi alterado estão marcados e
listados em [`UPSTREAM_DIFF.md`](UPSTREAM_DIFF.md).

A referência normativa do projeto é [`docs/spec.md`](docs/spec.md) (cópia local da spec v1.1; a versão
normativa vive no repositório do servidor). As convenções de código do upstream estão no
[`AGENTS.md`](AGENTS.md) ao lado — leia os dois antes de mudar qualquer coisa.

## Regras

- **Código upstream só muda em pontos marcados** `// PERSONAL:` (`# PERSONAL:` ou `<!-- PERSONAL: -->` onde o
  comentário for outro), sempre listados em `UPSTREAM_DIFF.md`, no mesmo commit que cria o ponto.
- **Nunca apagar** rotina, dia ou sessão no wger: criar versão nova e salvar snapshot antes de qualquer
  escrita; a anterior nunca é editada.
- **Todo `WorkoutLog` leva `routine`, `slot_entry` e `iteration`** — sem eles o log some das estatísticas.
- **Nenhum número vindo do LLM chega ao wger sem passar pelo validador** (schema → catálogo → regras do motor;
  o validador mora no serviço Coach, do lado do servidor).
- O que for genérico (ex.: cronômetro regressivo) é **candidato a PR upstream**, para encolher o fork.
- **Segredos nunca no git** (`.env`, chaves de API, keystores, credenciais). Nomes de modelo de LLM só no YAML
  do LiteLLM, no servidor; o código pede o alias da tarefa (`planner`, `chat`, `report`), nunca o nome do
  modelo.
- **Privacidade:** o LLM recebe faixa etária, perfil de treino, agregados e os textos livres que a pessoa
  escreve para a IA (perfil e feedback da sessão); nunca nome, e-mail ou id.
- **Convenções:** identificadores e código em inglês; textos ao usuário, prompts e docs em PT-BR; unidades em
  kg; fuso `America/Sao_Paulo`, datas sempre com fuso.

## Só o essencial vai ao GitHub

O repositório público leva só o produto, via script de publicação. Todo arquivo novo é de um de dois tipos:

- **produto:** código, testes, fixtures, documentação de uso;
- **processo:** spec, relatórios, rascunhos, resultados intermediários — fica só nos caminhos de processo
  (`docs/spec.md`, `docs/img/`, `docs/specs/`, `docs/spikes/`, `spikes/`, `evals/resultados/`,
  `tools/publicar/`) e nunca é publicado.

O revisor confere cada arquivo novo a cada ticket.
