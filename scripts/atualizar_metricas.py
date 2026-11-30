# -*- coding: utf-8 -*-
"""Atualiza as visualizações dos vídeos na aba Analytics (objeto METRICS embutido no index.html)
com os números públicos do canal @CanalMPAP, lidos pelo yt-dlp (sem chave de API).

Curtidas, comentários e inscritos NÃO são públicos nessa listagem: ficam com a última leitura
feita pela YouTube Data API (campo gerado_em). Para o engajamento continuar coerente, cada vídeo
guarda em "vl" as visualizações da mesma data das curtidas.

    python3 scripts/atualizar_metricas.py
"""
import json, os, re, subprocess, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")
CANAL = "https://www.youtube.com/channel/UCoNpV7Rtra7sTZCp6cX8J7g/videos"
RE_MET = re.compile(r"const METRICS=(\{.*?\});\n", re.S)


def main():
    out = subprocess.run(["yt-dlp", "-J", "--flat-playlist", "--extractor-args", "youtube:lang=pt", CANAL],
                         capture_output=True, text=True, timeout=900).stdout
    entradas = json.loads(out).get("entries") or []
    views = {e["id"]: e["view_count"] for e in entradas if e.get("view_count") is not None}
    if len(views) < 100:
        raise SystemExit(f"listagem do canal veio incompleta ({len(views)} vídeos); nada alterado")

    s = open(INDEX, encoding="utf-8").read()
    m = RE_MET.search(s)
    M = json.loads(m.group(1))
    hoje = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%d/%m/%Y")
    for vid, v in views.items():
        reg = M["m"].setdefault(vid, {"v": 0, "l": 0, "c": 0})
        if "vl" not in reg and reg.get("l") is not None:
            reg["vl"] = reg.get("v", 0)        # visualizações da data das curtidas (API)
        reg["v"] = v
    M["views_em"] = hoje
    tot = sum(views.values())
    hist = [h for h in M.get("hist", []) if h.get("data") != hoje]
    M["hist"] = hist + [{"data": hoje, "v": tot}]
    s = s[:m.start(1)] + json.dumps(M, ensure_ascii=False) + s[m.end(1):]
    open(INDEX, "w", encoding="utf-8").write(s)
    print(f"visualizações atualizadas: {len(views)} vídeos · total {tot:,} ({hoje})".replace(",", "."))


if __name__ == "__main__":
    main()
