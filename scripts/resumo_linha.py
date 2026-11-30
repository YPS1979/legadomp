# -*- coding: utf-8 -*-
"""Gera dados/linha.js com o resumo da Linha do Tempo (linha-do-tempo.html) para o card da aba Início.

    python3 scripts/resumo_linha.py
"""
import re, os, json, html, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    h = open(os.path.join(ROOT, "linha-do-tempo.html"), encoding="utf-8").read()
    marcos = []
    for tipo, attrs, corpo in re.findall(r'<li class="marco [a-z]+" data-tipo="([^"]+)"([^>]*)>(.*?)</li>', h, re.S):
        dm = re.search(r'data-membros="([^"]*)"', attrs); du = re.search(r'data-unidades="([^"]*)"', attrs)
        membros = [x for x in html.unescape(dm.group(1)).split("|") if x] if dm else []
        unidades = [x for x in html.unescape(du.group(1)).split("|") if x] if du else []
        dt = re.search(r'<time datetime="([^"]+)"', corpo).group(1)
        tit = re.search(r'<h3 id="[^"]+">(.*?)</h3>', corpo, re.S).group(1)
        res = re.search(r'<p class="res">(.*?)</p>', corpo, re.S)
        link = re.search(r'<a class="(?:ler|vid)" href="(https://[^"]+)"', corpo)
        marcos.append({"data": dt, "tipo": html.unescape(tipo), "titulo": html.unescape(re.sub(r"<[^>]+>", "", tit)),
                       "res": html.unescape(re.sub(r"<[^>]+>", "", res.group(1)))[:500] if res else "",
                       "link": html.unescape(link.group(1)) if link else "", "membros": membros, "unidades": unidades})
    anos = sorted(m["data"][:4] for m in marcos)
    datados = sorted((m for m in marcos if len(m["data"]) == 10), key=lambda m: m["data"], reverse=True)
    resumo = {"total": len(marcos), "inicio": anos[0], "fim": anos[-1],
              "por_tipo": collections.Counter(m["tipo"] for m in marcos).most_common(),
              "ultimos": [{k: m[k] for k in ("data", "tipo", "titulo")} for m in datados[:3]],
              "marcos": marcos}
    open(os.path.join(ROOT, "dados", "linha.js"), "w", encoding="utf-8").write(
        "window.__LINHA=" + json.dumps(resumo, ensure_ascii=False) + ";")
    print(f"linha.js: {resumo['total']} marcos, {resumo['inicio']}–{resumo['fim']}")


if __name__ == "__main__":
    main()
