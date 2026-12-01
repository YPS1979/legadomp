# -*- coding: utf-8 -*-
"""Corrige notícias do portal mpap.mp.br gravadas com o título genérico da página
("MPAP - Ministério Público do Estado do Amapá - MPAP"): reconstrói o título a partir do
endereço da notícia (slug), devolvendo acentos e maiúsculas pela forma mais usada da palavra
no próprio acervo. Também é usado pelo atualizar.py para notícias novas.

    python3 scripts/titulos_slug.py          # mostra
    python3 scripts/titulos_slug.py --gravar # corrige dados/news_*.js
"""
import collections, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A

GENERICO = re.compile(r"^\s*MPAP\s*-\s*Minist", re.I)
PALAVRA = re.compile(r"[0-9A-Za-zÀ-ÿ]+")
FIM_FRASE = re.compile(r"[.!?:\"“\n]\s*$")


def vocabulario(itens):
    voc = collections.defaultdict(collections.Counter)
    for x in itens:
        tx = (x.get("txt") or x.get("texto") or "")[:3000]      # corpo do texto: títulos usam Maiúsculas Em Tudo
        for w in PALAVRA.findall(x.get("titulo") or ""):
            voc[A.norm(w).lower()][w.lower()] += 1                # do título, só a acentuação
        for m in PALAVRA.finditer(tx):
            w = m.group(0)
            antes = tx[max(0, m.start() - 3):m.start()]
            if (m.start() == 0 or FIM_FRASE.search(antes)) and w[:1].isupper() and not w.isupper():
                w = w.lower()            # início de frase não conta como nome próprio
            voc[A.norm(w).lower()][w] += 1
    return voc


def forma(w, voc):
    c = voc.get(w)
    if not c: return w
    low = collections.Counter()
    for k, v in c.items(): low[k.lower()] += v
    best = low.most_common(1)[0][0]
    tot = sum(c.values())
    if sum(v for k, v in c.items() if k.isupper() and len(k) > 1) > tot / 2: return best.upper()
    if len(w) > 2 and sum(v for k, v in c.items() if k[:1].isupper() and not k.isupper()) >= 0.7 * tot:
        return best[:1].upper() + best[1:]
    return best


def titulo_do_slug(url, voc):
    s = re.sub(r"-\d+$", "", url.rstrip("/").rsplit("/", 1)[1]).strip("-").replace("mp-ap", "mpap_")
    ws = ["MP-AP" if w == "mpap_" else forma(w, voc) for w in s.split("-") if w]
    t = " ".join(ws)
    return t[:1].upper() + t[1:]


def main():
    D = A.carregar()
    voc = vocabulario(D["__NEWS"] + D["__CLIPPING"])
    n = 0
    for x in D["__NEWS"]:
        if GENERICO.match(x.get("titulo") or ""):
            x["titulo"] = titulo_do_slug(x["url"], voc); n += 1
            if "--gravar" not in sys.argv: print(x["titulo"])
    if "--gravar" in sys.argv and n:
        A.atualizar_index("news", A.gravar("__NEWS", "news", D["__NEWS"])); A.gravar_meta()
    print(f"títulos reconstruídos: {n}")


if __name__ == "__main__":
    main()
