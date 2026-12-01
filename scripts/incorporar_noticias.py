# -*- coding: utf-8 -*-
"""Incorpora ao painel o arquivo noticias_novas.json gerado por coletar_noticias_mac.py.

    python3 scripts/incorporar_noticias.py caminho/noticias_novas.json

- ignora notícias que já estão no painel (compara a URL decodificada)
- classifica cada notícia nova por área CNMP (mesma regra do restante do acervo)
- refaz o cruzamento "repercute notícia do portal" das matérias de clipping próximas
- regrava dados/news_*.js e dados/clipping_*.js
"""
import json, sys, datetime as dt
from urllib.parse import unquote
import atualizar as A
import titulos_slug as T


def chave(url):
    return unquote(url or "").rstrip("/").lower()


def main():
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    novas = json.load(open(sys.argv[1], encoding="utf-8"))["noticias"]
    D = A.carregar()
    news, clip = D["__NEWS"], D["__CLIPPING"]
    vistos = {chave(n["url"]) for n in news}
    voc = T.vocabulario(news + clip)

    add = []
    for n in novas:
        if not n.get("titulo") or not n.get("txt") or chave(n["url"]) in vistos: continue
        vistos.add(chave(n["url"]))
        tit = A.limpa(n["titulo"])
        if T.GENERICO.match(tit): tit = T.titulo_do_slug(n["url"], voc)   # página sem título próprio
        item = {"titulo": tit, "url": n["url"], "data": n.get("data", ""),
                "txt": A.limpa(n["txt"]), "cat": n.get("cat", "")}
        for k in ("fonte", "data_aprox"):
            if n.get(k): item[k] = n[k]
        area, conf = A.classifica((item["titulo"] + " ") * 2 + item["txt"][:6000])
        if area: item["area"], item["aconf"] = area, conf
        add.append(item)
    print(f"no arquivo: {len(novas)} · já existiam: {len(novas) - len(add)} · novas: {len(add)}")
    if not add: return

    news = news + add
    # repercussão: só as matérias de clipping até 7 dias em volta das notícias novas
    datas = [A.pdata(n["data"]) for n in add if A.pdata(n["data"])]
    if datas:
        ini, fim = min(datas) - dt.timedelta(days=7), max(datas) + dt.timedelta(days=7)
        alvo = [c for c in clip if not c.get("repercute") and A.pdata(c.get("data")) and ini <= A.pdata(c["data"]) <= fim]
        antes = sum(1 for c in alvo if c.get("repercute"))
        for c in alvo:  # enriquecer_clipping recalcula área/membros também; preserva os existentes
            area, memb = c.get("area"), c.get("membros")
            A.enriquecer_clipping([c], [], add)
            if area: c["area"] = area
            if memb: c["membros"] = memb
        print(f"clipping que passou a repercutir notícia do portal: {sum(1 for c in alvo if c.get('repercute')) - antes}")
        A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", clip))

    A.atualizar_index("news", A.gravar("__NEWS", "news", news))
    for n in sorted(add, key=lambda x: A.pdata(x["data"]) or dt.date.min):
        print(f"  + {n['data']}  {n.get('area', '—'):38.38}  {n['titulo'][:70]}")
    A.gravar_meta()
    print(f"notícias: {len(news)}")


if __name__ == "__main__":
    main()
