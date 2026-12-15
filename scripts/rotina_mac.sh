#!/bin/bash
# Rotina diária no Mac: coleta as notícias do portal mpap.mp.br dos últimos 7 dias e
# envia para o GitHub em entrada/noticias_novas.json. O agendamento na nuvem
# incorpora esse arquivo ao painel e atualiza o link publicado.
# Instalada por instalar_rotina_mac.sh; roda pelo launchd (br.mp.legado.noticias).

PASTA="$HOME/LegadoMPAP"
REPO="$PASTA/legadomp"
LOG="$PASTA/rotina.log"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"

exec >>"$LOG" 2>&1
echo "=== $(date '+%d/%m/%Y %H:%M') ==="
cd "$REPO" || { echo "pasta do repositório não encontrada"; exit 1; }

# rede lenta: tenta de novo antes de desistir (arquivos de dados grandes)
ok=0
for t in 1 2 3; do
  if git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=180 pull -q --rebase origin main; then ok=1; break; fi
  echo "git pull falhou (tentativa $t)"; sleep 60
done
[ "$ok" = 1 ] || { echo "falha no git pull"; exit 1; }

TMP="$PASTA/coleta.json"
/usr/bin/python3 scripts/coletar_noticias_mac.py --dias 7 --saida "$TMP" || { echo "falha na coleta"; exit 1; }

# junta com um arquivo ainda não processado pela nuvem (sem repetir notícias)
mkdir -p entrada
/usr/bin/python3 - "$TMP" entrada/noticias_novas.json <<'PY'
import json, sys, os
novo = json.load(open(sys.argv[1], encoding="utf-8"))
dest = sys.argv[2]
ant = json.load(open(dest, encoding="utf-8")) if os.path.exists(dest) else {"noticias": []}
vistos, todas = set(), []
for n in novo["noticias"] + ant["noticias"]:
    if n["url"] not in vistos:
        vistos.add(n["url"]); todas.append(n)
novo["noticias"] = todas
json.dump(novo, open(dest, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"entrada/noticias_novas.json: {len(todas)} notícias")
PY

# transcrição dos vídeos novos sem legenda e dos vídeos do YouTube no clipping (só depois de rodar uma vez
# o transcrever_mac.sh); usa o login do YouTube do Chrome, que o YouTube exige ("confirme que não é um robô")
if [ -x "$PASTA/whisper-env/bin/python" ]; then
  PATH="$PASTA/whisper-env/bin:$PATH" "$PASTA/whisper-env/bin/python" scripts/transcrever_whisper.py --limite 5 --navegador chrome \
    || echo "falha na transcrição (segue sem ela)"
fi

git add entrada/noticias_novas.json
if git diff --cached --quiet; then echo "nada novo para enviar"; exit 0; fi
git -c user.name="Rotina Mac" -c user.email="rotina-mac@users.noreply.github.com" \
    commit -q -m "Notícias do portal coletadas no Mac em $(date '+%d/%m/%Y')"
for i in 1 2 3; do
  git push -q origin main && { echo "enviado ao GitHub"; exit 0; }
  sleep 20; git pull -q --rebase origin main
done
echo "falha no envio ao GitHub"; exit 1
