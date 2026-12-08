# -*- coding: utf-8 -*-
"""Completa a categoria "Eleições do PGJ" da Linha do Tempo com as notícias do acervo sobre
as eleições, listas tríplices, nomeações e posses do procurador-geral de Justiça do MP-AP
que ainda não estavam na aba (portal antigo e portal atual).

Pode ser rodado de novo: remove os marcos que ele mesmo inseriu antes (data-origem="pgj")
e insere outra vez. Para incluir uma eleição nova, acrescente o título exato em SELECAO.

    python3 scripts/linha_eleicoes_pgj.py
"""
import re, os, sys, html, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A
import linha_do_tempo_arquivo as L

TIPO = "Eleições do PGJ"
SELECAO = [
    "Sete candidatos disputam amanhã o cargo de procurador-geral",
    "Eleição para Procurador-Geral de Justiça será dia 06/02",
    "Posse do novo Procurador-Geral de Justiça e da Corregedora-Geral do MP-AP",
    "Formada a Lista Tríplice para escolha do novo Procurador-Geral de Justiça",
    "Decisão do TJAP mantém eleição do Ministério Público do Amapá",
    "Novo Procurador-Geral de Justiça do MP-AP, Roberto Alvares, é empossado no cargo para o biênio 2015-2017",
    "MP-AP realiza teste do software “Sistema Votus” que será utilizado nas eleições para Procurador-Geral de Justiça, em dezembro",
    "Reunião Pública valida sistema eletrônico de votação para procurador(a)-geral de Justiça do MP-AP, biênio 2021-2023",
    "Governador Waldez Góes nomeia promotor Paulo Celso Ramos como procurador-geral de Justiça do MP-AP, para o biênio 2023/2025",
    "Colégio de Procuradores define data para escolha do PGJ do Amapá para biênio 2025-2027",
    "Comissão Eleitoral valida sistema Votus e conclui procedimentos para eleição da lista tríplice do MP-AP",
    "MP-AP define lista tríplice para escolha do procurador-geral de justiça no biênio 2027-2029",
    "Alexandre Monteiro é reconduzido ao cargo de procurador-geral de justiça do MP-AP",
]


def marco_html(n, mid):
    if n.get("fonte"):                                   # portal antigo: mesmo formato do arquivo
        li, iso = L.marco_html(n, TIPO, mid)
        return li.replace('data-origem="arquivo"', 'data-origem="pgj"'), iso
    d = A.pdata(n["data"]); iso = d.isoformat(); e = html.escape
    txt = re.sub(r"^Atualizado em [\d/]+ [\d:]+\.\s*", "", n["txt"])
    return (f'<li class="marco esq" data-tipo="{e(TIPO)}" data-origem="pgj">\n'
            f' <span class="ponto" aria-hidden="true">{L.ICONE[TIPO]}</span>\n'
            f' <article class="card" aria-labelledby="{mid}">\n'
            f'  <p class="meta"><time datetime="{iso}">{d.day} de {L.MESES[d.month-1]} de {d.year}</time> · '
            f'<span class="tipo t-eleições-do-pgj">{e(TIPO)}</span></p>\n'
            f'  <h3 id="{mid}">{e(n["titulo"].rstrip("."))}</h3>\n'
            f'  <p class="res">{e(L.resumo(txt, n["titulo"]))}</p>'
            f'<p><a class="ler" href="{e(n["url"])}" target="_blank" rel="noopener">'
            f'Ler a notícia completa<span class="sr"> (abre em nova aba)</span> →</a></p>\n'
            f' </article>\n</li>'), iso


def main():
    h = open(L.ARQ, encoding="utf-8").read()
    news = {n["titulo"]: n for n in A.carregar()["__NEWS"]}
    h = re.sub(r'<li class="marco [a-z]+" data-tipo="[^"]+" data-origem="pgj"[^>]*>.*?</li>', "", h, flags=re.S)
    novos = collections.defaultdict(list)
    for i, titulo in enumerate(SELECAO):
        n = news.get(titulo)
        if not n: raise SystemExit(f"notícia não encontrada: {titulo}")
        li, iso = marco_html(n, f"mp{i}")
        novos[iso[:4]].append((iso, li))

    for ano, itens in novos.items():
        ini = h.find(f'<section class="bloco-ano" id="m{ano}"')
        if ini < 0: raise SystemExit(f"ano {ano} não existe na linha do tempo")
        a = h.find('<ol class="tl">', ini) + len('<ol class="tl">'); b = h.find("</ol>", a)
        datados, so_ano = list(itens), []
        for m in L.LI_RE.finditer(h[a:b]):
            if m.group(1) == "mes": continue
            iso = re.search(r'datetime="([^"]+)"', m.group(0)).group(1)
            (datados if len(iso) > 4 else so_ano).append((iso, m.group(0)))
        datados.sort(key=lambda x: x[0], reverse=True)
        partes, mes_ant = [], None
        for iso, li in datados:
            mes = L.MESES[int(iso[5:7]) - 1]
            if mes != mes_ant:
                partes.append(f'<li class="mes" aria-hidden="true"><span>{mes}</span></li>'); mes_ant = mes
            partes.append(li)
        if so_ano:
            partes.append('<li class="mes" aria-hidden="true"><span>Memorial do MP-AP</span></li>')
            partes += [li for _, li in so_ano]
        k = 0; saida = []
        for p in partes:
            if p.startswith('<li class="marco'):
                p = re.sub(r'^<li class="marco [a-z]+"', f'<li class="marco {("dir", "esq")[k % 2]}"', p); k += 1
            saida.append(p)
        h = h[:a] + "".join(saida) + h[b:]

    marcos = re.findall(r'<li class="marco [a-z]+" data-tipo="([^"]+)"', h)
    cont = collections.Counter(marcos)
    h = re.sub(r"<strong>\d+</strong>marcos", f"<strong>{len(marcos)}</strong>marcos", h)
    h = re.sub(r'<option value="">Todos \(\d+\)</option>', f'<option value="">Todos ({len(marcos)})</option>', h)
    for tipo, n in cont.items():
        h = re.sub(r'(<option value="' + re.escape(html.escape(tipo)) + r'">[^<(]*)\(\d+\)', rf"\g<1>({n})", h)
    for ano in re.findall(r'<section class="bloco-ano" id="m(\d{4})"', h):
        ini = h.find(f'<section class="bloco-ano" id="m{ano}"'); fim = h.find("</section>", ini)
        n = len(re.findall(r'<li class="marco ', h[ini:fim]))
        h = re.sub(rf'(<a href="#m{ano}" data-n=")\d+(")', rf"\g<1>{n}\g<2>", h)
    open(L.ARQ, "w", encoding="utf-8").write(h)
    print(f"{TIPO}: +{sum(len(v) for v in novos.values())} marcos ({cont[TIPO]} na categoria) · total {len(marcos)}")
    print(", ".join(f"{a}: +{len(v)}" for a, v in sorted(novos.items())))
    import marcos_citacoes; marcos_citacoes.main()
    import resumo_linha; resumo_linha.main()


if __name__ == "__main__":
    main()
