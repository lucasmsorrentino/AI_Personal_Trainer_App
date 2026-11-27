#!/bin/sh
# Publica wger, PowerSync e Coach com HTTPS no nome MagicDNS do notebook:
#   https://<fqdn>       -> wger (nginx)  443  -> http://127.0.0.1:8081
#   https://<fqdn>:8443  -> PowerSync    8443  -> http://127.0.0.1:8082
#   https://<fqdn>:10000 -> Coach       10000  -> http://127.0.0.1:8083
#
# As portas de destino seguem a ordem do Compose (o compose.yaml usa
# ${WGER_HTTP_PORT:-8081} e irmãs, com o .env da raiz carregado), mas é a
# presença que decide a fonte (E1): a variável definida no ambiente — mesmo
# vazia — vale o valor dela; senão vale a última linha NOME= do ./.env — só
# WGER_HTTP_PORT, POWERSYNC_HTTP_PORT e COACH_HTTP_PORT, sem source e sem
# imprimir outra linha (aspas em volta e \r no fim são tolerados) —, mesmo
# vazia; senão o padrão. O valor escolhido sempre passa pela validação: tem
# de ser inteiro de 1 a 65535 — valor vazio é erro de configuração e aborta
# antes de qualquer publicação. É de propósito que isso difere do Compose
# (que, com valor vazio, aplicaria o padrão): falhar alto em vez de adivinhar.
#
# Os três serviços publicam portas apenas no loopback (127.0.0.1) do host,
# então o serve aponta para um endereço fixo, que não muda quando os
# containers são recriados.
#
# Nunca apaga a configuração do serve (comando de reset) e nunca sobrescreve
# rota de outro destino: o retrato atual (tailscale serve status --json) é
# lido e cada porta é classificada pela identidade da rota ANTES de qualquer
# escrita —
#   livre: porta sem TCP e sem Web                  -> publica;
#   exatamente a rota desta stack (ver abaixo)      -> não faz nada;
#   qualquer outra coisa na porta                   -> sai com erro citando a
#        porta e o que está lá, sem publicar nada (nenhuma escrita parcial).
# É rota desta stack somente com TCP em modo HTTPS, uma única chave de Web na
# porta, handler único no caminho "/", só o campo Proxy apontando para o
# destino desta stack (com ou sem "/" no fim) e AllowFunnel desligado —
# handler Path/Text/Redirect, proxy só em subcaminho, TCPForward ou Funnel
# ligado é conflito, não rota livre.
#
# Uso, sempre da raiz do repositório. Sem operador definido o serve pede sudo;
# depois de `sudo tailscale set --operator=<usuario>` (uma vez), roda sem sudo:
#   sh deploy/tailscale-serve.sh
set -eu

port_from_environment() {
  # Imprime o valor da variável e devolve 0 quando ela está definida no
  # ambiente — mesmo vazia; devolve 1 quando não está (E1: presença decide).
  case "$1" in
    WGER_HTTP_PORT)
      if [ "${WGER_HTTP_PORT+x}" = x ]; then
        printf '%s' "${WGER_HTTP_PORT-}"
        return 0
      fi
      ;;
    POWERSYNC_HTTP_PORT)
      if [ "${POWERSYNC_HTTP_PORT+x}" = x ]; then
        printf '%s' "${POWERSYNC_HTTP_PORT-}"
        return 0
      fi
      ;;
    COACH_HTTP_PORT)
      if [ "${COACH_HTTP_PORT+x}" = x ]; then
        printf '%s' "${COACH_HTTP_PORT-}"
        return 0
      fi
      ;;
  esac
  return 1
}

port_from_env_file() {
  # Imprime o valor da última linha NOME= do ./.env — mesmo vazia — e devolve
  # 0; devolve 1 quando o arquivo não existe ou não tem a linha. Sem source
  # e sem imprimir outra linha.
  [ -f ./.env ] || return 1
  match="$(grep "^$1=" ./.env | tail -n 1)"
  [ -n "$match" ] || return 1
  printf '%s' "${match#"$1="}"
}

resolve_port() {
  name="$1"
  default="$2"
  value="$(port_from_environment "$name")" && from_environment=1 || from_environment=0
  from_env_file=0
  if [ "$from_environment" -eq 0 ]; then
    value="$(port_from_env_file "$name")" && from_env_file=1 || from_env_file=0
  fi
  if [ "$from_environment" -eq 0 ] && [ "$from_env_file" -eq 0 ]; then
    value="$default"
  fi
  cr="$(printf '\r')"
  value="${value%"$cr"}"
  case "$value" in
    '"'*'"') value="${value#'"'}"; value="${value%'"'}" ;;
    "'"*"'") value="${value#"'"}"; value="${value%"'"}" ;;
  esac
  case "$value" in
    '' | *[!0-9]*)
      ;;
    *)
      no_leading_zeros="${value#"${value%%[!0]*}"}"
      [ -n "$no_leading_zeros" ] || no_leading_zeros=0
      if [ "$no_leading_zeros" -ge 1 ] && [ "$no_leading_zeros" -le 65535 ]; then
        printf '%s' "$value"
        return 0
      fi
      ;;
  esac
  echo "ERRO: $name=$value não é porta válida (inteiro de 1 a 65535) — nada foi publicado" >&2
  exit 1
}

wger_port="$(resolve_port WGER_HTTP_PORT 8081)"
powersync_port="$(resolve_port POWERSYNC_HTTP_PORT 8082)"
coach_port="$(resolve_port COACH_HTTP_PORT 8083)"
destino_wger="http://127.0.0.1:${wger_port}"
destino_powersync="http://127.0.0.1:${powersync_port}"
destino_coach="http://127.0.0.1:${coach_port}"

echo "== serve antes da publicação =="
tailscale serve status

# Decide, para as três portas, entre publicar / manter / abortar — e só
# escreve depois de classificar as três (nenhuma publicação parcial). O Python
# lê o status --json no stdin e imprime, no stdout, o plano (uma linha por
# rota); conflito sai no stderr com código 1 e o script aborta aí.
plano=$(tailscale serve status --json | python3 -c '
import json
import sys

rotas = [
    ("443", sys.argv[1]),
    ("8443", sys.argv[2]),
    ("10000", sys.argv[3]),
]
status = json.load(sys.stdin)
tcp = status.get("TCP") or {}
web = status.get("Web") or {}
funnel = status.get("AllowFunnel") or {}


def items(dictionary):
    return ", ".join(f"{field}={dictionary[field]}" for field in sorted(dictionary))


def describe_site(site):
    handlers = site.get("Handlers") or {}
    if not handlers:
        return "sem handlers"
    parts = []
    for path in sorted(handlers):
        parts.append(f"{path} ({items(handlers[path])})")
    return "; ".join(parts)


conflitos = []
for porta, destino in rotas:
    keys = sorted(k for k in web if k.endswith(":" + porta))
    if porta not in tcp and not keys:
        print(f"publicar:{porta} {destino}")
        continue
    occupancy = []
    if porta in tcp:
        mode = tcp[porta]
        if isinstance(mode, dict):
            occupancy.append("TCP " + items(mode))
        else:
            occupancy.append(f"TCP {mode}")
    for key in keys:
        line = f"Web {key}: {describe_site(web[key])}"
        if funnel.get(key):
            line += " [AllowFunnel ligado]"
        occupancy.append(line)
    # Rota exatamente desta stack: TCP em modo HTTPS, uma única chave de Web
    # na porta, handler único no caminho "/", só o campo Proxy apontando para
    # o destino desta stack (com ou sem "/" no fim) e AllowFunnel desligado.
    handlers = {}
    if (
        tcp.get(porta) == {"HTTPS": True}
        and len(keys) == 1
        and not funnel.get(keys[0])
    ):
        handlers = web[keys[0]].get("Handlers") or {}
    if set(handlers) == {"/"}:
        handler = handlers["/"]
        if set(handler) == {"Proxy"} and handler["Proxy"] in (destino, destino + "/"):
            print(f"ok:{porta} {destino}")
            continue
    summary = "; ".join(occupancy)
    conflitos.append(
        f"https://<fqdn>:{porta} está com {summary}; esta stack publicaria {destino}"
    )

if conflitos:
    print("ERRO: porta do serve já ocupada por outra coisa — nada foi publicado:", file=sys.stderr)
    for line in conflitos:
        print(f"  {line}", file=sys.stderr)
    sys.exit(1)
' "$destino_wger" "$destino_powersync" "$destino_coach")

# Publica apenas as rotas livres; as que já apontam para esta stack ficam.
publicar=$(printf '%s\n' "$plano" | sed -n 's/^publicar://p')
if [ -n "$publicar" ]; then
  printf '%s\n' "$publicar" | while IFS=' ' read -r porta destino; do
    echo "-> publicando :${porta} -> ${destino}"
    tailscale serve --bg --https="$porta" "$destino"
  done
else
  echo "nada a publicar: as três rotas já apontam para esta stack"
fi

echo
echo "== serve depois da publicação =="
tailscale serve status
