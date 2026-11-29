#!/bin/bash
# Instala no Mac a rotina diária de coleta das notícias do portal mpap.mp.br.
# Rode uma vez no Terminal:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/YPS1979/legadomp/main/scripts/instalar_rotina_mac.sh)"
set -e
PASTA="$HOME/LegadoMPAP"
REPO="$PASTA/legadomp"
PLIST="$HOME/Library/LaunchAgents/br.mp.legado.noticias.plist"
HORA=5; MINUTO=0   # todo dia às 05:00 (o painel na nuvem atualiza às 05:47)

echo ""
echo "== Rotina diária de notícias do Legado MP-AP =="
echo ""

if ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
  echo "O macOS precisa das 'ferramentas de linha de comando'. Uma janela vai abrir:"
  echo "clique em Instalar, espere terminar e rode este mesmo comando de novo."
  /usr/bin/xcode-select --install || true
  exit 1
fi

echo "Cole o token do GitHub e aperte Enter (nada aparece enquanto você cola; é normal):"
read -rs TOKEN </dev/tty
echo ""
if [ -z "$TOKEN" ]; then echo "Nenhum token colado. Rode de novo."; exit 1; fi

# guarda o token no Chaves (Keychain) do macOS, só para github.com
git config --global credential.helper osxkeychain
printf "protocol=https\nhost=github.com\nusername=YPS1979\npassword=%s\n\n" "$TOKEN" | git credential-osxkeychain store
unset TOKEN

mkdir -p "$PASTA"
if [ -d "$REPO/.git" ]; then
  echo "Atualizando a cópia do repositório…"
  git -C "$REPO" pull -q --rebase origin main
else
  echo "Baixando o repositório (pode levar alguns minutos)…"
  git clone -q --depth 1 https://github.com/YPS1979/legadomp.git "$REPO"
fi

echo "Testando o envio ao GitHub…"
if ! git -C "$REPO" push -q --dry-run origin main 2>/dev/null; then
  echo "O GitHub recusou o token. Confira se ele tem permissão de escrita em YPS1979/legadomp e rode de novo."
  exit 1
fi

cp "$REPO/scripts/rotina_mac.sh" "$PASTA/rotina.sh"
chmod +x "$PASTA/rotina.sh"

mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>br.mp.legado.noticias</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$PASTA/rotina.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$HORA</integer><key>Minute</key><integer>$MINUTO</integer></dict>
  <key>StandardOutPath</key><string>$PASTA/launchd.log</string>
  <key>StandardErrorPath</key><string>$PASTA/launchd.log</string>
</dict></plist>
EOF
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"

echo ""
echo "Rodando a primeira coleta agora (alguns minutos)…"
/bin/bash "$PASTA/rotina.sh" || true
tail -n 15 "$PASTA/rotina.log"

echo ""
echo "Pronto. A rotina roda todo dia às 05:00 (se o Mac estiver dormindo, roda quando ele acordar)."
echo "Registro: $PASTA/rotina.log"
echo "Para desinstalar: launchctl unload \"$PLIST\" && rm \"$PLIST\""
