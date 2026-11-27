# `lib/personal/l10n/` · textos do código próprio

Os textos de tela escritos para o fork **não entram** nos `.arb` do wger
(`lib/l10n/app_*.arb`): cada chave nova lá é um ponto alterado no código de
origem e uma linha em [`UPSTREAM_DIFF.md`](../../../UPSTREAM_DIFF.md), e os
tickets da fase «Treino no app» disputariam os mesmos dois arquivos. Aqui cada
função guarda os seus textos num arquivo Dart dela, em português e inglês, e o
idioma é escolhido pelo `Locale` da tela.

## A convenção

- Cada função que mostra texto ao usuário tem um arquivo `<função>_strings.dart`
  **na pasta dela**, com uma classe de textos que tem um construtor `of(BuildContext)` e
  um campo ou método por texto. Aqui só vivem os ajudantes, o exemplo e uma exceção:
  [`login_feedback_strings.dart`](login_feedback_strings.dart), os textos do resultado de
  uma tentativa de login. Eles servem a um ponto `// PERSONAL:` dentro do `AuthCard` do
  upstream, que não tem pasta própria em `lib/personal/` onde pôr o arquivo.
- O texto em português vem primeiro (`pt:` antes de `en:`): é o que o dono lê.
  O inglês é o que aparece em qualquer outro idioma.
- Nenhuma chave nova em `lib/l10n/app_*.arb` para texto do código próprio.
- Os ajudantes ficam em [`personal_locale.dart`](personal_locale.dart):
  - `localized<T>(context, pt: ..., en: ...)` devolve o texto no idioma da tela;
  - `isPortuguese(context)` diz se o idioma da tela é português (qualquer
    país) — para os raros casos em que a escolha não é entre dois textos.

## O exemplo completo

[`example_strings.dart`](example_strings.dart) é o exemplo citado nesta
convenção — copie o molde dele:

```dart
abstract class ExampleStrings {
  factory ExampleStrings.of(BuildContext context) => localized(
    context,
    pt: const _ExampleStringsPt(),
    en: const _ExampleStringsEn(),
  );

  const ExampleStrings._();

  /// Texto simples.
  String get welcome;

  /// Texto com parâmetro.
  String minutes(int n);
}

class _ExampleStringsPt extends ExampleStrings {
  const _ExampleStringsPt() : super._();

  @override
  String get welcome => 'Bem-vindo';

  @override
  String minutes(int n) => n == 1 ? '1 minuto' : '$n minutos';
}

class _ExampleStringsEn extends ExampleStrings {
  const _ExampleStringsEn() : super._();

  @override
  String get welcome => 'Welcome';

  @override
  String minutes(int n) => n == 1 ? '1 minute' : '$n minutes';
}
```

Uso num widget, sem nada de configuração extra — o `Locale` vem do
`MaterialApp` que já existe:

```dart
final strings = ExampleStrings.of(context);
Text(strings.welcome);
Text(strings.minutes(2)); // «2 minutos» ou «2 minutes»
```

O plural na mão (`n == 1 ? ... : ...`) é de propósito: a convenção não puxa um
pacote de pluralização — quando um texto precisar de mais de duas formas, a
classe da função resolve do jeito que o texto pedir.

## Não é para traduzir o app inteiro

Esta pasta cobre **só o código próprio** (`lib/personal/`). Os textos do wger
continuam nos `app_*.arb`, e nenhum texto que já esteja lá (como o aviso de
plano não baixado) migra para cá.
