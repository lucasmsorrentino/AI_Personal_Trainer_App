# `lib/personal/` · código novo do fork

Aqui vive **só** código novo do projeto — nada de upstream. O resto de `lib/` é o app wger original
(`wger-project/flutter` 2.1.2), que só muda nos pontos marcados com `// PERSONAL:` listados em
[`UPSTREAM_DIFF.md`](../../UPSTREAM_DIFF.md).

O que entra aqui, por fase da spec (`docs/spec.md` › Roadmap):

- aba **Personal**: chat com ferramentas, cartões de aprovação, onboarding, relatório semanal e replanejamento
  a cada mesociclo (F4);
- o que sobrar de app nos componentes do Coach (F1+): consumo das respostas validadas do serviço Coach;
- componentes que a F2/F3 do lado do app precisarem e que não existam no upstream.

O que for genérico e reutilizável pelo upstream (ex.: cronômetro regressivo) é candidato a PR upstream em vez
de morar aqui — encolhe o diff do fork.

Os textos de tela do código próprio ficam em arquivos Dart por função, em português e inglês — a convenção
está em [`lib/personal/l10n/README.md`](l10n/README.md).

As regras do projeto estão no [`CLAUDE.md`](../../CLAUDE.md) e na spec (`docs/spec.md` › Guia para agentes de
código). Os testes espelham esta pasta em [`test/personal/`](../../test/personal/).
