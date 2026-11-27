#!/usr/bin/env bash
# Instala o vigia do Wi-Fi do notebook: a cada 2 minutos, se o wlo1 não está conectado,
# pede ao NetworkManager para reconectar com a senha que já está guardada no sistema.
#
# Por quê: em 26/11/2026, às 03:31, uma falha de associação com o roteador deixou o wlo1
# parado em «need-auth» (esperando alguém digitar a senha) até as 08:24, sem nova tentativa.
# A senha é do sistema (psk-flags 0); basta pedir a reconexão.
#
# Uso: sudo bash ~/wifi-watchdog-install.sh
# Desfazer: sudo systemctl disable --now wifi-watchdog.timer
#           sudo rm /etc/systemd/system/wifi-watchdog.{service,timer} /usr/local/sbin/wifi-watchdog
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Rode com sudo: sudo bash $0"
  exit 1
fi

cat > /usr/local/sbin/wifi-watchdog <<'EOF'
#!/bin/sh
# Reconecta o Wi-Fi quando o NetworkManager desiste depois de uma queda do roteador.
DEV=wlo1
export LC_ALL=C

# Código numérico do estado do dispositivo no NetworkManager (não depende do idioma):
# 100 conectado; 40-90 conectando (60 = esperando a senha); 20 indisponível; 30 desconectado.
state() {
  nmcli -g GENERAL.STATE device show "$DEV" 2>/dev/null | cut -d' ' -f1
}

s=$(state)
case "$s" in
  100) exit 0 ;;
  60)
    # Um pedido de senha de poucos segundos faz parte de uma conexão normal: espera e confere.
    sleep 60
    s=$(state)
    [ "$s" = 100 ] && exit 0
    ;;
  40|50|70|80|90) exit 0 ;;  # conexão em andamento
esac

logger -t wifi-watchdog "$DEV no estado ${s:-desconhecido}; pedindo reconexão"
if nmcli device connect "$DEV" >/dev/null 2>&1; then
  logger -t wifi-watchdog "$DEV reconectado"
else
  logger -t wifi-watchdog "reconexão de $DEV falhou; nova tentativa em 2 minutos"
fi
EOF
chmod 755 /usr/local/sbin/wifi-watchdog

cat > /etc/systemd/system/wifi-watchdog.service <<'EOF'
[Unit]
Description=Reconecta o Wi-Fi quando o NetworkManager desiste
After=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/wifi-watchdog
EOF

cat > /etc/systemd/system/wifi-watchdog.timer <<'EOF'
[Unit]
Description=Confere o Wi-Fi a cada 2 minutos

[Timer]
OnBootSec=2min
OnUnitActiveSec=2min

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now wifi-watchdog.timer
systemctl start wifi-watchdog.service

echo
echo "Vigia do Wi-Fi instalado."
systemctl list-timers wifi-watchdog.timer --no-pager | head -2
echo "Última execução: $(systemctl show wifi-watchdog.service -p Result --value)"
