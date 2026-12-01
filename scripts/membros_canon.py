# -*- coding: utf-8 -*-
"""Nome canônico de cada membro do MP-AP (tabela em membros_alias.json).

    python3 scripts/membros_canon.py   # aplica ao clipping, à Linha do Tempo e ao index.html
"""
import json, os, re, sys
BASE = os.path.dirname(os.path.abspath(__file__))
ALIAS = {k: v for k, v in json.load(open(os.path.join(BASE, "membros_alias.json"), encoding="utf-8")).items() if not k.startswith("_")}


def canon(n):
    return ALIAS.get(n, n)


def canon_lista(ms):
    out = []
    for m in ms:
        c = canon(m)
        if c not in out: out.append(c)
    return out


def main():
    sys.path.insert(0, BASE)
    import atualizar as A
    D = A.carregar(); C = D["__CLIPPING"]; n = 0
    for c in C:
        if c.get("membros"):
            novo = canon_lista(c["membros"])
            if novo != c["membros"]: c["membros"] = novo; n += 1
    A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", C))
    print(f"clipping: membros unificados em {n} matérias")
    idx = os.path.join(A.ROOT, "index.html"); s = open(idx, encoding="utf-8").read()
    js = "const MEMB_ALIAS=" + json.dumps(ALIAS, ensure_ascii=False) + ";"
    if "const MEMB_ALIAS=" in s: s = re.sub(r"const MEMB_ALIAS=\{.*?\};", lambda m: js, s, count=1)
    else: s = re.sub(r"(const MEMBROS=\[.*?\];)", lambda m: m.group(1) + "\n" + js, s, count=1)
    open(idx, "w", encoding="utf-8").write(s)
    import marcos_citacoes; marcos_citacoes.main()
    import resumo_linha; resumo_linha.main()


if __name__ == "__main__":
    main()
