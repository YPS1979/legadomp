# -*- coding: utf-8 -*-
"""Insere na Linha do Tempo (linha-do-tempo.html) marcos institucionais tirados das
notícias do portal antigo mp.ap.gov.br (1998–2011, recuperadas do Wayback Machine).

A seleção é curada à mão (lista SELECAO abaixo): só momentos institucionais que cabem
nas categorias da aba e que ainda não estavam na linha do tempo. Pode ser rodado de novo:
remove os marcos que ele mesmo inseriu antes (ids "mw…") e insere outra vez.

    python3 scripts/linha_do_tempo_arquivo.py
"""
import re, os, sys, html, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQ = os.path.join(ROOT, "linha-do-tempo.html")

# (título exato da notícia, categoria da linha do tempo)
SELECAO = [
    ("Promotor de Justiça é homenageado pelo Conselho Federal de Farmácia", "Reconhecimento"),
    ("MPEA vai ganhar primeira Sede própria", "Institucional"),
    ("Procurador recebe mais alta honraria do Estado", "Reconhecimento"),
    ("Sai a lista tríplice para a escolha do novo procurador-geral", "Eleições do PGJ"),
    ("Nicolau Crispino aclamado como corregedor-geral do MPE", "Corregedoria-Geral"),
    ("EDITAL DE REMOÇÃO Nº. 001/2007", "Remoção e promoção"),
    ("Posse do Procurador-Geral de Justiça e da Corregedora-Geral", "Posses"),
    ("Prêmio Innovare", "Reconhecimento"),
    ("Ministério Público Estadual recebe prêmio Direitos Humanos 2007.", "Reconhecimento"),
    ("Registro Cidadão ganha prêmio nacional.", "Reconhecimento"),
    ('Procurador-Geral de Justiça recebe Título de "Cidadão de Macapá"', "Reconhecimento"),
    ("CNMP ratifica decisão do Tribunal de Justiça Estadual e mantém Promotores de Justiça candidatos a PGJ", "Eleições do PGJ"),
    ("Inauguração das reformas e ampliações do prédio da PGJ", "Institucional"),
    ("Egrégio Colégio de Procuradores aprova fusão de Promotorias", "Institucional"),
    ("Márcio Augusto Alves é condecorado pelo TCE/AP", "Reconhecimento"),
    ("Ministério Público cria Promotoria de Defesa da Mulher", "Institucional"),
    ("MP-AP lança edital para Concurso Público", "Concursos"),
    ("Candidatos aprovados em Concurso Público tomam posse no Ministério Público", "Posses"),
    ("Procurador de Justiça Jayme Henrique Ferreira é eleito o novo Corregedor-Geral do Ministério Público do Amapá", "Corregedoria-Geral"),
    ("Procuradora-Geral de Justiça lança programa de Gestão de Pessoas e Qualidade de Vida", "Inovação"),
    ("Membros e servidores do Ministério Público são apresentados ao novo sistema processual", "Inovação"),
]
ICONE = {"Corregedoria-Geral": "⚖", "Institucional": "●", "Remoção e promoção": "⇄", "Inovação": "✦",
         "Concursos": "✍", "Reconhecimento": "★", "Eleições do PGJ": "☑", "Posses": "✒", "Memorial": "⌂",
         "Ouvidoria": "☏"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
LI_RE = re.compile(r'<li class="(mes|marco [a-z]+)"[^>]*>.*?</li>', re.S)


ORIGINAL = os.path.join(ROOT, "entrada", "arquivo", "legado_mpap_wayback.json")


def texto_original(url):
    """Texto com as quebras de linha do arquivo original: separa subtítulo e assinatura do corpo."""
    import json
    for x in json.load(open(ORIGINAL, encoding="utf-8")):
        if url.endswith(x["ts"] + "/" + x["u"]):
            linhas = [l.strip() for l in x["x"].split("\n") if l.strip()]
            # descarta linhas que são só nome de autor (2–4 palavras em maiúscula inicial)
            linhas = [l for l in linhas if not re.fullmatch(r"(?:[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+ ?){2,4}", l)]
            # o subtítulo (1ª linha) ganha ponto final; as demais quebras são de diagramação
            out = ""
            for i, l in enumerate(linhas):
                sep = "" if i == 0 else (". " if i == 1 and not re.search(r"[.!?:;…]$", linhas[0])
                                         and l[:1].isupper() else " ")
                out += sep + l
            return out
    return None


def resumo(txt, titulo):
    txt = re.sub(r"^\[Data aproximada[^\]]*\]\s*", "", txt)
    txt = re.sub(r"^[:\s]*" + re.escape(titulo) + r"\s*", "", txt)   # título repetido no início
    txt = re.sub(r"\s+", " ", txt).strip(" :")
    if len(txt) <= 420: return txt
    corte = txt[:420].rsplit(" ", 1)[0]
    return corte.rstrip(",;:") + "…"


def marco_html(n, tipo, mid):
    d = A.pdata(n["data"])
    if n.get("data_aprox"):
        quando = f"{MESES[d.month-1]} de {d.year} (data aproximada)"
        iso = f"{d.year}-{d.month:02d}"
    else:
        quando = f"{d.day} de {MESES[d.month-1]} de {d.year}"
        iso = d.isoformat()
    cls = "t-" + tipo.lower().replace(" ", "-")
    e = html.escape
    return (f'<li class="marco esq" data-tipo="{e(tipo)}" data-origem="arquivo">\n'
            f' <span class="ponto" aria-hidden="true">{ICONE[tipo]}</span>\n'
            f' <article class="card" aria-labelledby="{mid}">\n'
            f'  <p class="meta"><time datetime="{iso}">{quando}</time> · <span class="tipo {cls}">{e(tipo)}</span></p>\n'
            f'  <h3 id="{mid}">{e(n["titulo"].rstrip("."))}</h3>\n'
            f'  <p class="res">{e(resumo(texto_original(n["url"]) or n["txt"], n["titulo"]))}</p>'
            f'<p><a class="ler" href="{e(n["url"])}" target="_blank" rel="noopener">'
            f'Ler a notícia no arquivo do portal antigo<span class="sr"> (abre em nova aba)</span> →</a></p>\n'
            f' </article>\n</li>'), iso


def main():
    h = open(ARQ, encoding="utf-8").read()
    news = {n["titulo"]: n for n in A.carregar()["__NEWS"] if n.get("fonte")}

    # remove inserções anteriores deste script
    h = re.sub(r'<li class="marco [a-z]+" data-tipo="[^"]+" data-origem="arquivo"[^>]*>.*?</li>', "", h, flags=re.S)

    novos = collections.defaultdict(list)
    for i, (titulo, tipo) in enumerate(SELECAO):
        n = news.get(titulo)
        if not n: raise SystemExit(f"notícia não encontrada: {titulo}")
        li, iso = marco_html(n, tipo, f"mw{i}")
        novos[iso[:4]].append((iso, li))

    for ano, itens in novos.items():
        ini = h.find(f'<section class="bloco-ano" id="m{ano}"')
        if ini < 0: raise SystemExit(f"ano {ano} não existe na linha do tempo")
        a = h.find('<ol class="tl">', ini) + len('<ol class="tl">'); b = h.find("</ol>", a)
        datados, so_ano = list(itens), []
        for m in LI_RE.finditer(h[a:b]):
            if m.group(1) == "mes": continue
            iso = re.search(r'datetime="([^"]+)"', m.group(0)).group(1)
            (datados if len(iso) > 4 else so_ano).append((iso, m.group(0)))
        datados.sort(key=lambda x: x[0], reverse=True)
        partes, mes_ant = [], None
        for iso, li in datados:
            mes = MESES[int(iso[5:7]) - 1]
            if mes != mes_ant:
                partes.append(f'<li class="mes" aria-hidden="true"><span>{mes}</span></li>'); mes_ant = mes
            partes.append(li)
        if so_ano:
            partes.append('<li class="mes" aria-hidden="true"><span>Memorial do MP-AP</span></li>')
            partes += [li for _, li in so_ano]
        # alterna esquerda/direita
        lado = ["dir", "esq"]; k = 0; saida = []
        for p in partes:
            if p.startswith('<li class="marco'):
                p = re.sub(r'^<li class="marco [a-z]+"', f'<li class="marco {lado[k % 2]}"', p); k += 1
            saida.append(p)
        h = h[:a] + "".join(saida) + h[b:]

    # contadores: total no destaque e no filtro por categoria, e data-n da régua de anos
    marcos = re.findall(r'<li class="marco [a-z]+" data-tipo="([^"]+)"', h)
    cont = collections.Counter(marcos)
    h = re.sub(r"<strong>\d+</strong>marcos", f"<strong>{len(marcos)}</strong>marcos", h)
    h = re.sub(r'<option value="">Todos \(\d+\)</option>', f'<option value="">Todos ({len(marcos)})</option>', h)
    for tipo, n in cont.items():
        h = re.sub(r'(<option value="' + re.escape(html.escape(tipo)) + r'">[^<(]*)\(\d+\)', rf"\g<1>({n})", h)
    for ano in novos:
        ini = h.find(f'<section class="bloco-ano" id="m{ano}"'); fim = h.find("</section>", ini)
        n = len(re.findall(r'<li class="marco ', h[ini:fim]))
        h = re.sub(rf'(<a href="#m{ano}" data-n=")\d+(")', rf"\g<1>{n}\g<2>", h)
    open(ARQ, "w", encoding="utf-8").write(h)
    print(f"marcos inseridos: {sum(len(v) for v in novos.values())} · total na linha do tempo: {len(marcos)}")
    print(", ".join(f"{a}: +{len(v)}" for a, v in sorted(novos.items())))
    import marcos_citacoes; marcos_citacoes.main()
    import resumo_linha; resumo_linha.main()


if __name__ == "__main__":
    main()
