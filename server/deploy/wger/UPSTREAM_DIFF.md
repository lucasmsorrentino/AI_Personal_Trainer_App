# Pontos upstream da imagem do wger

O código do wger não está copiado neste repositório. `patch.py` aplica estes dois
pontos `# PERSONAL:` durante o build de `Dockerfile`, sobre `docker.io/wger/server:2.7.0`
(caminhos dentro de `/home/wger/src`):

| Arquivo | Ponto | Mudança |
| --- | --- | --- |
| `wger/manager/models/log.py` | antes de `weight_target` no `WorkoutLog` | `weight_text = models.CharField(max_length=60, null=True, blank=True)` |
| `wger/manager/api/serializers.py` | entre `'weight'` e `'weight_target'` no `WorkoutLogSerializer.Meta.fields` | expõe `weight_text` na API REST e no `upload-powersync-data` (o mesmo serializer serve aos dois) |

Não há migração do Django: a coluna vem de `add-weight-text-column.sh`. Nenhum
tratador, endpoint, migração ou regra de sincronização do wger muda.

Candidato a PR upstream: um campo de texto curto na carga da série é genérico.
