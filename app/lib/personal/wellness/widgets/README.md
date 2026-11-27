# wellness/widgets · campos reaproveitados pelo check-in e pelo fechamento

## `PainInput`

O campo de dores do check-in (RF-07) e do fechamento (RF-08).

```dart
PainInput(
  initial: saved.pains, // opcional: o que o campo mostra de início
  onChanged: (List<Pain>? pains) { ... },
)
```

- Começa em «Não respondido», com duas opções: «Sem dor» e «Com dor». Tocar de novo na opção escolhida volta
  a «Não respondido».
- «Com dor» abre uma dor: intensidade de 1 a 10, região (a lista de `BodyRegion`), lado («Esquerdo», «Direito»,
  «Os dois») e uma nota opcional de até 100 caracteres. Pescoço, meio das costas e lombar não pedem o lado
  (valem «os dois»).
- «Adicionar outra dor» abre mais uma, até três; cada uma tem «Remover». Remover a última volta a «Não
  respondido».
- `onChanged` entrega `List<Pain>?`: **nulo** para não respondido, **lista vazia** para sem dor. Só entram na
  lista as dores completas (intensidade, região e lado); enquanto nenhuma estiver completa, entrega nulo.
- Os textos estão em `pain_strings.dart`, em português e inglês.
