#!/bin/bash
# Transcreve com o Whisper, no Mac, os vídeos do @CanalMPAP que estão sem transcrição.
# Rode uma vez no Terminal (pode fechar e rodar de novo: continua de onde parou):
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/YPS1979/legadomp/main/scripts/transcrever_mac.sh)"
# Usa a cópia do repositório e a senha do GitHub já instaladas pela rotina de notícias
# (instalar_rotina_mac.sh). Instala o necessário só dentro de ~/LegadoMPAP.
set -e
PASTA="$HOME/LegadoMPAP"
REPO="$PASTA/legadomp"
ENV="$PASTA/whisper-env"
LOG="$PASTA/transcricao.log"

echo ""
echo "== Transcrição dos vídeos do Legado MP-AP (Whisper) =="
echo ""
if [ ! -d "$REPO/.git" ]; then
  echo "Não achei $REPO. Instale antes a rotina de notícias (instalar_rotina_mac.sh)."
  exit 1
fi
git -C "$REPO" pull -q --rebase origin main

# uv: instala um Python novo só para esta tarefa, sem mexer no do sistema
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "Instalando o uv (gerenciador de Python)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
fi
if [ ! -x "$ENV/bin/python" ]; then
  echo "Preparando o ambiente (primeira vez: alguns minutos)…"
  uv venv -q --python 3.12 "$ENV"
fi
if [ "$(uname -m)" = "arm64" ]; then MOTOR="mlx-whisper"; else MOTOR="faster-whisper"; fi
uv pip install -q --python "$ENV/bin/python" -U "yt-dlp[default]" "$MOTOR" imageio-ffmpeg deno \
  || uv pip install -q --python "$ENV/bin/python" -U "yt-dlp[default]" "$MOTOR" imageio-ffmpeg

# atualiza a rotina diária instalada: passa a transcrever também os vídeos novos
[ -f "$PASTA/rotina.sh" ] && cp "$REPO/scripts/rotina_mac.sh" "$PASTA/rotina.sh"

echo "Transcrevendo (o modelo é baixado na primeira vez, ~1,5 GB)."
echo "O Mac fica acordado enquanto isso roda. Registro: $LOG"
echo ""
export PATH="$ENV/bin:$PATH"
caffeinate -i "$ENV/bin/python" "$REPO/scripts/transcrever_whisper.py" "$@" 2>&1 | tee -a "$LOG"
