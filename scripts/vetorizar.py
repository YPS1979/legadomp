# -*- coding: utf-8 -*-
"""Vetoriza o acervo (vídeos, notícias e clipping) para a busca por significado do painel.

Cada item vira um vetor numérico pela análise semântica latente (TF-IDF + SVD), calculada
só com o próprio acervo: palavras que aparecem nos mesmos contextos ficam próximas
("menor infrator" perto de "adolescente em conflito com a lei"). A pergunta digitada no
painel é transformada no mesmo espaço com os vetores das palavras, sem internet nem chave.

Gera dados/vetores.js (window.__VET). Rodar depois de atualizar os dados:

    python3 scripts/vetorizar.py
"""
import base64, json, os, re, sys, unicodedata
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD

K = 160                 # dimensões dos vetores
MAX_TERMOS = 30000
SAIDA = os.path.join(A.ROOT, "dados", "vetores.js")
PARE = set("""a ao aos as ate com como da das de dela dele deles do dos e ela elas ele eles em entre era essa esse esta
este eu foi foram ha isso isto ja la lhe mais mas me mesmo meu minha muito na nas nao nem no nos nossa nosso num numa
o os ou para pela pelas pelo pelos por qual quando que quem se sem ser seu seus sua suas so tambem te tem ter um uma
umas uns vai vao voce voces esta estao estava foi sao sera tinha tem ainda aqui ali entao porque sobre apos onde cada
todo toda todos todas outro outra outros outras pode podem fazer faz feito vez vezes dia dias ano anos sim bem agora
gente coisa coisas tipo assim ne ta pra pro hoje ontem tambem ja""".split())


def fold(s):
    return unicodedata.normalize("NFD", (s or "").lower()).encode("ascii", "ignore").decode()


def radical(w):
    """mesma regra no painel (index.html, vetRadical): junta singular e plural"""
    if len(w) > 4:
        if w.endswith("oes") or w.endswith("aes"): return w[:-3] + "ao"
        if w.endswith("ais"): return w[:-3] + "al"
        if w.endswith("eis"): return w[:-3] + "el"
        if w.endswith("ns"): return w[:-2] + "m"
        if w.endswith("s") and not w.endswith("ss"): return w[:-1]
    return w


def tokens(s):
    return [radical(w) for w in re.findall(r"[a-z][a-z0-9]+", fold(s)) if w not in PARE and len(w) > 2]


def fnv(s):
    """hash FNV-1a de 32 bits (mesma função no painel) para casar o vetor com o item"""
    h = 0x811c9dc5
    for b in s.encode("utf-8"):
        h ^= b; h = (h * 0x01000193) & 0xffffffff
    return h


def unidades(D):
    """mesmos pedaços da busca do painel: vídeo em trechos de 40 falas, notícia e clipping inteiros"""
    out = []   # (tipo, chave, texto)
    for d in D["__RAW"]:
        segs = d.get("segs") or []
        if segs:
            for j, i in enumerate(range(0, len(segs), 40)):
                pre = (d.get("t", "") + " " + (d.get("tema") or "") + " ") if i == 0 else (d.get("t", "") + " ")
                out.append(("v", f"{d['id']}#{j}", pre + " ".join(s[1] for s in segs[i:i + 40])))
        else:
            out.append(("v", f"{d['id']}#0", d.get("t", "") + " " + (d.get("tema") or "") + " " + (d.get("txt") or d.get("resumo") or "")))
    for n in D["__NEWS"]:
        out.append(("n", n["url"], (n.get("titulo") or "") + " " + (n.get("titulo") or "") + " " + (n.get("txt") or "")))
    for c in D["__CLIPPING"]:
        out.append(("c", c["url"], (c.get("titulo") or "") + " " + (c.get("titulo") or "") + " " + (c.get("resumo") or "") + " " + (c.get("texto") or "") + " " + (c.get("fala") or "")))
    return out


def q8(m):
    """int8 por linha: valor ≈ byte * escala"""
    esc = np.abs(m).max(axis=1) / 127.0
    esc[esc == 0] = 1e-9
    return np.round(m / esc[:, None]).astype(np.int8), esc.astype(np.float32)


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def main():
    D = A.carregar()
    U = unidades(D)
    tf = TfidfVectorizer(analyzer=tokens, sublinear_tf=True, min_df=3, max_df=0.35, max_features=MAX_TERMOS, dtype=np.float32)
    X = tf.fit_transform([t for _, _, t in U])
    svd = TruncatedSVD(n_components=K, algorithm="randomized", n_iter=7, random_state=1)
    Dv = svd.fit_transform(X)
    Dv /= np.linalg.norm(Dv, axis=1, keepdims=True) + 1e-9
    T = svd.components_.T.astype(np.float32)          # termos × K
    termos = tf.get_feature_names_out().tolist()
    Tq, Ts = q8(T); Dq, Ds = q8(Dv.astype(np.float32))
    vet = {"k": K, "termos": termos, "idf": [round(float(x), 3) for x in tf.idf_],
           "tv": b64(Tq), "ts": b64(Ts),
           "tipo": "".join(t for t, _, _ in U), "h": b64(np.array([fnv(c) for _, c, _ in U], dtype=np.uint32)),
           "dv": b64(Dq), "ds": b64(Ds)}
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write("window.__VET=" + json.dumps(vet, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"vetores: {len(U)} itens ({sum(1 for t,_,_ in U if t=='v')} trechos de vídeo, "
          f"{len(D['__NEWS'])} notícias, {len(D['__CLIPPING'])} clipping), {len(termos)} termos, {K} dimensões, "
          f"{os.path.getsize(SAIDA)/1e6:.1f} MB")
    return tf, svd, U, Dv


if __name__ == "__main__":
    main()
