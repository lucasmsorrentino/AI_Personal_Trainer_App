# Privacidade

## O que vai para o modelo de linguagem

O planejamento (gerar ou replanejar o mesociclo) vai à API da Anthropic: desde
25/11/2026 o `planner` de `config/litellm.yaml` é o Claude Opus 5.5, com crédito
de API, e a Z.ai é a reserva dele (o GLM-5.4 e depois o GLM-5.3-Flash). O chat e
os relatórios seguem na API da Z.ai. O conteúdo é o mesmo para qualquer
provedor — o que vai e o que nunca vai não muda:

- a faixa etária e o perfil de treino, com os textos livres do perfil (restrições, filosofia e prioridade) como
  estão escritos;
- o resumo do progresso: adesão por semana, treinos feitos e o balanço de cada exercício;
- o check-in e o fechamento de cada treino: sono, energia, esforço geral e dores, com a região do corpo e a
  nota curta que a pessoa escrever;
- a carga que a pessoa anota em texto numa série (por exemplo, a cor do elástico), como está escrita;
- o feedback que a pessoa escreve ao fechar cada sessão (o campo «Feedback para o seu Personal de IA» do app),
  como está escrito.

Nunca vão nome, e-mail, usuário nem ids. Por isso, não escreva nos textos livres nome, contato ou outro dado que
identifique alguém.

Toda chamada ao modelo fica registrada na tabela `llm_call`.

## Uso com outras pessoas (LGPD)

Este sistema foi feito para o uso pessoal de uma só pessoa, no servidor dela. Nesse uso, a LGPD (Lei
13.709/2018) não se aplica: o art. 4º, I, deixa de fora o tratamento feito por pessoa natural para fins
exclusivamente particulares e não econômicos.

Quem instalar o sistema para treinar outras pessoas passa a tratar dados pessoais delas e precisa olhar pelo
menos três pontos:

- **Dado sensível.** O perfil, o check-in e o fechamento de cada treino e o feedback podem trazer lesões, dores
  e limitações. Isso é dado de saúde, que a lei trata como dado pessoal sensível (art. 5º, II) e só permite
  tratar nas hipóteses do art. 11, como o consentimento específico e destacado.
- **Aviso à pessoa.** Ela precisa saber, antes de escrever, que o texto vai para um serviço de IA de terceiros.
  O nome do campo no app diz para quem é o texto, mas não substitui esse aviso.
- **Provedor fora do Brasil.** A Anthropic (planejamento) e a Z.ai (chat, relatórios e reserva do
  planejamento) ficam fora do país: há transferência internacional de dados (arts. 33 a 36). Confira
  também por quanto tempo cada provedor guarda o que recebe.

Esta nota é uma observação de projeto, não um parecer jurídico.
