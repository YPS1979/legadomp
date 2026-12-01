# -*- coding: utf-8 -*-
"""Marca em cada marco da Linha do Tempo (linha-do-tempo.html) os membros e as unidades do MP-AP
citados, e põe os filtros "membro" e "unidade" ao lado de "Mostrar".

Texto analisado: título + resumo do marco + texto integral da notícia ligada a ele (quando é
uma notícia do portal que está no acervo). Unidades: scripts/unidades.json (mesma lista do
Buscar e do Clipping). Membros: os nomes do índice de citações do clipping.
Pode ser rodado de novo: refaz as marcações e os filtros.

    python3 scripts/marcos_citacoes.py
"""
import os, re, sys, json, html, unicodedata, collections
BASE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(BASE)
sys.path.insert(0, BASE)
import atualizar as A
import membros_canon as MC

ARQ = os.path.join(ROOT, "linha-do-tempo.html")
fold = lambda t: unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def main():
    h = open(ARQ, encoding="utf-8").read()
    D = A.carregar()
    textos = {n["url"]: n.get("txt", "") for n in D["__NEWS"]}
    # membros: um nome por pessoa (grafia acentuada), só nome + sobrenome
    nomes = {}
    for c in D["__CLIPPING"]:
        for m in c.get("membros", []):
            f = fold(m)
            if len(f.split()) >= 2 and (f not in nomes or len(unicodedata.normalize("NFD", m)) > len(unicodedata.normalize("NFD", nomes[f]))):
                nomes[f] = m
    for m in MC.ALIAS:                       # variantes também casam, e viram o nome canônico
        nomes.setdefault(fold(m), m)
    # aceita até 3 nomes do meio entre o primeiro e o último ("Ivana Lúcia Franco Cei" = "Ivana Cei")
    chave = {}
    for f, n in nomes.items():
        w = f.split(); k = w[0] + " " + w[-1]; ant = chave.get(k)
        if ant is None or (len(n.split()), -len(unicodedata.normalize("NFD", n))) < (len(ant.split()), -len(unicodedata.normalize("NFD", ant))):
            chave[k] = n
    pad = lambda f: re.escape(f.split()[0]) + r"(?: [a-z]+){0,3}? " + re.escape(f.split()[-1])
    rx_m = re.compile(r"(?<![a-z0-9])(" + "|".join(pad(f) for f in sorted(nomes, key=len, reverse=True)) + r")(?![a-z0-9])")
    achar = lambda f: {chave[x.split()[0] + " " + x.split()[-1]] for x in rx_m.findall(re.sub(r"[^a-z0-9]+", " ", f))
                       if x.split()[0] + " " + x.split()[-1] in chave}
    U = json.load(open(os.path.join(BASE, "unidades.json"), encoding="utf-8"))
    for u in U: u["rx"] = re.compile(r"(?<![a-z0-9])(?:" + u["regex"] + ")")

    cont_m, cont_u = collections.Counter(), collections.Counter()

    def marca(m):
        li, corpo = m.group(1), m.group(2)
        li = re.sub(r' data-(membros|unidades)="[^"]*"', "", li)
        tit = re.search(r'<h3 id="[^"]+">(.*?)</h3>', corpo, re.S)
        res = re.search(r'<p class="res">(.*?)</p>', corpo, re.S)
        lk = re.search(r'<a class="(?:ler|vid)" href="([^"]+)"', corpo)
        t = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", x.group(1))) for x in (tit, res) if x)
        if lk: t += " " + textos.get(html.unescape(lk.group(1)), "")
        f = " " + fold(t) + " "
        ms = sorted({MC.canon(x) for x in achar(f)})
        us = [u["nome"] for u in U if u["rx"].search(f)]
        cont_m.update(ms); cont_u.update(us)
        e = lambda v: html.escape("|".join(v), quote=True)
        return li[:-1] + f' data-membros="{e(ms)}" data-unidades="{e(us)}">' + corpo

    h = re.sub(r'(<li class="marco [a-z]+" data-tipo="[^"]+"[^>]*>)(.*?</li>)', marca, h, flags=re.S)

    # filtros: remove os de uma rodada anterior e recoloca ao lado de "Mostrar"
    h = re.sub(r'<label class="rot" for="f-mb">.*?</select>', "", h, flags=re.S)
    h = re.sub(r'<label class="rot" for="f-un">.*?</select>', "", h, flags=re.S)
    op_m = '<option value="">Todos os membros</option>' + "".join(
        f'<option value="{html.escape(n)}">{html.escape(n)} ({k})</option>' for n, k in sorted(cont_m.items(), key=lambda x: (-x[1], x[0])))
    grupos = collections.OrderedDict()
    for u in U:
        if cont_u[u["nome"]]: grupos.setdefault(u["grupo"], []).append(u["nome"])
    op_u = '<option value="">Todas as unidades</option>' + "".join(
        f'<optgroup label="{html.escape(g)}">' + "".join(f'<option value="{html.escape(n)}">{html.escape(n)} ({cont_u[n]})</option>' for n in ns) + "</optgroup>"
        for g, ns in grupos.items())
    novos = (f'<label class="rot" for="f-mb">Membro:</label><select class="sel sel2" id="f-mb">{op_m}</select>'
             f'<label class="rot" for="f-un">Unidade:</label><select class="sel sel2" id="f-un">{op_u}</select>')
    i = h.find('<select class="sel" id="f-m">'); j = h.find("</select>", i) + len("</select>")
    h = h[:j] + novos + h[j:]
    if ".sel2{" not in h:
        h = h.replace("</style>", "\n.filtros .in{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center}.sel2{max-width:260px}\n</style>", 1)

    # o filtro passa a combinar categoria, membro e unidade
    velho = "var f=sel.value;\n   var n=0;pn.querySelectorAll('.marco').forEach(function(m){var ok=!f||m.dataset.tipo===f;m.hidden=!ok;if(ok)n++});"
    novo = ("var f=sel.value,fm=(pn.querySelector('#f-mb')||{}).value||'',fu=(pn.querySelector('#f-un')||{}).value||'';\n"
            "   var tem=function(v,x){return !x||('|'+(v||'')+'|').indexOf('|'+x+'|')>=0};\n"
            "   var n=0;pn.querySelectorAll('.marco').forEach(function(m){var ok=(!f||m.dataset.tipo===f)&&tem(m.dataset.membros,fm)&&tem(m.dataset.unidades,fu);m.hidden=!ok;if(ok)n++});")
    if velho in h:
        h = h.replace(velho, novo)
        h = h.replace("  sel.addEventListener('change',function(){\n   var f=sel.value,",
                      "  var aplicar=function(){\n   var f=sel.value,", 1)
    if "pn.querySelectorAll('#f-mb,#f-un')" not in h:
        h = h.replace("st.textContent=n+' itens exibidos';if(anim){montar(pn);window.scrollTo({top:pn.offsetTop,behavior:'auto'})}\n  });",
                      "st.textContent=n+' itens exibidos';if(anim){montar(pn);window.scrollTo({top:pn.offsetTop,behavior:'auto'})}\n  };\n"
                      "  sel.addEventListener('change',aplicar);pn.querySelectorAll('#f-mb,#f-un').forEach(function(s){s.addEventListener('change',aplicar)});", 1)
    open(ARQ, "w", encoding="utf-8").write(h)
    print(f"marcos com membro: {sum(1 for x in re.findall(r'data-membros=\"([^\"]*)\"', h) if x)} · com unidade: {sum(1 for x in re.findall(r'data-unidades=\"([^\"]*)\"', h) if x)}")
    print("membros mais citados:", cont_m.most_common(5)); print("unidades:", cont_u.most_common(6))


if __name__ == "__main__":
    main()
