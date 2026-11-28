# -*- coding: utf-8 -*-
import os, csv, re

BASE=os.path.dirname(__file__)
FLAT=os.path.join(BASE,"flat_pt.txt")
DR=os.path.join(BASE,"dates_range.txt")
VF=os.path.join(BASE,"videos_fonte.txt")
TDIR=os.path.join(BASE,"transcricoes")
CUTOFF_ISO="2013-01-01"

HEADER=["ID","Título","Tipo de fonte","Formato/Gênero","Programa/Seção","Link","Data",
"Tema principal","Subtema / palavras-chave","Participantes / vozes","Local / comunidade",
"Resumo","Trecho-chave (timestamp ou citação)","Duração (vídeo)","Transcrição"]

# ---- flat: id -> (title, dur_seconds) and index order
flat={}; order={}
i=0
for line in open(FLAT,encoding="utf-8"):
    line=line.rstrip("\n")
    if not line: continue
    p=line.split("\\t")
    if len(p)<2: p=line.split("\t")
    vid=p[0].strip()
    title=p[1].strip() if len(p)>1 else ""
    dur=p[2].strip() if len(p)>2 else ""
    flat[vid]=(title,dur); order[vid]=i; i+=1

# ---- dates: id -> iso
iso={}
for line in open(DR,encoding="utf-8"):
    line=line.strip()
    if not line: continue
    a=line.split()
    if len(a)>=2 and re.match(r"\d{4}-\d{2}-\d{2}",a[1]):
        iso[a[0]]=a[1]
# from videos_fonte (DD/MM/AAAA)
for line in open(VF,encoding="utf-8"):
    line=line.strip()
    if not line: continue
    parts=[x.strip() for x in line.split("¦")]
    vid=parts[0]; d=parts[3]
    dd,mm,yy=d.split("/")
    iso.setdefault(vid, "%s-%s-%s"%(yy,mm,dd))

# in-range set
ids=[v for v in iso if iso[v]>=CUTOFF_ISO and v in flat]
# sort newest first, tie-break by channel order (index asc)
ids.sort(key=lambda v:(iso[v], -order.get(v,0)), reverse=True)

def hms(sec):
    try: s=int(float(sec))
    except: return ""
    return "%02d:%02d:%02d"%(s//3600,(s%3600)//60,s%60)

def after_dash(t):
    for sep in [" - "," – "," — "]:
        if sep in t: return t.split(sep,1)[1].strip()
    return ""
def strip_date(s): return re.sub(r"\s*\d{1,2}/\d{1,2}\s*$","",s).strip()

def categorize(title):
    u=title.upper(); retr="RETRANSMISS" in u
    if retr:
        if "RADAR MP" in u or "PODCAST" in u:
            te=after_dash(title) or "Institucional"
            return ("Podcast","Radar MP (retransmissão)",te,te,"Retransmissão do podcast Radar MP: %s."%(te or title))
        if "INFORME MP" in u:
            te=after_dash(title) or "Institucional"
            return ("Podcast","Informe MP (retransmissão)",te,te,"Retransmissão do programa Informe MP: %s."%(te or title))
        if "JORNAL" in u:
            ed=(re.search(r"ed\.?\s*([\d/]+)",title) or [None,""])[1]
            return ("Cobertura","Jornal MP-AP (retransmissão)","Telejornal institucional","Notícias MP-AP; edição %s"%ed,"Retransmissão do telejornal Jornal MP-AP (ed. %s)."%ed)
    if "INFORME MP" in u:
        te=after_dash(title) or "Institucional"
        return ("Podcast","Informe MP",te,te,"Episódio do programa Informe MP: %s."%(te or title))
    if "PODCAST" in u or "RADAR MP" in u:
        te=after_dash(title) or "Institucional"
        return ("Podcast","Radar MP",te,te,"Episódio do podcast Radar MP: %s."%(te or title))
    if "JORNAL" in u:
        dm=(re.search(r"dia\s*([\d/]+)",title,re.I) or [None,""])[1]
        head=title.split(":",1)[1].strip() if ":" in title else ""
        sub=head if head else ("Notícias MP-AP"+((" ; edição "+dm) if dm else ""))
        res=("Reportagem do Jornal MP-AP: %s."%head) if head else ("Edição do telejornal Jornal MP-AP%s."%((" ("+dm+")") if dm else ""))
        return ("Cobertura","Jornal MP-AP","Telejornal institucional",sub,res)
    if "SAÚDE CIDAD" in u or "SAUDE CIDAD" in u:
        st=strip_date(re.sub(r"SA[ÚU]DE CIDAD[ÃA]:?","",title,flags=re.I).strip())
        return ("Podcast","Saúde Cidadã","Saúde",st,"Programa Saúde Cidadã: %s."%st)
    # --- séries e programas identificados pelo título ---
    if "MINUTO ELEITORA" in u:   # alguns títulos vêm truncados ("Eleitora") no canal
        # título no formato "Assunto: pergunta? | Minuto Eleitoral"
        te=title.split("|")[0].strip() or title
        return ("Série","Minuto Eleitoral","Eleitoral",te,"Episódio da série Minuto Eleitoral: %s."%te)
    if "CAO CAST" in u:
        ep=(re.search(r"EP\.?\s*(\d+)",u) or [None,""])[1]
        sub=("Episódio %s"%ep) if ep else title
        return ("Podcast","CAO Cast","Institucional",sub,"Episódio do podcast CAO Cast%s."%((" — ep. "+ep) if ep else ""))
    if "EXPOFEIRA" in u:
        ed=(re.search(r"#\s*(\d+)",u) or [None,""])[1]
        sub=("Cobertura Expofeira"+((" #"+ed) if ed else ""))
        return ("Cobertura","RTV MP na Expofeira","Evento institucional",sub,
                "Cobertura da RTV MP na Expofeira%s."%((" (#"+ed+")") if ed else ""))
    if "RTV MP" in u:
        return ("Institucional","RTV MP","Comunicação institucional",title,"Vídeo institucional da RTV MP: %s."%title)
    if "SESSÃO DO CPJ" in u or "SESSAO DO CPJ" in u or "COLÉGIO DE PROCURADORES" in u:
        ses=(re.search(r"(\d+ª?\s*SESSÃO)",u) or [None,""])[1]
        return ("Institucional","Sessões e Colegiados","Órgãos colegiados",ses or title,
                "Transmissão de sessão de órgão colegiado: %s."%title)
    if "CAPACITAÇÃO" in u or "CAPACITACAO" in u or "TREINAMENTO" in u:
        return ("Institucional","Capacitações","Capacitação",title,"Capacitação institucional: %s."%title)
    if "SEMINARIO" in u or "SEMINÁRIO" in u or "AQUILOMBAR" in u or "CONGRESSO" in u or "WORKSHOP" in u:
        return ("Evento","Eventos","Evento institucional",title,"Cobertura de evento: %s."%title)
    return ("Institucional","Institucional","Institucional",title,"Vídeo institucional: %s."%title)

def transc(vid):
    p=os.path.join(TDIR,vid+".txt")
    if not os.path.exists(p): return "A transcrever"
    c=open(p,encoding="utf-8").read().strip()
    if not c or c=="__SEM_LEGENDA__": return "Sem legenda disponível"
    return "transcricoes/"+vid+".txt"

rows=[]
for n,vid in enumerate(ids,1):
    title,dur=flat[vid]
    fmt,prog,tema,sub,res=categorize(title)
    y,m,d=iso[vid].split("-")
    data="%s/%s/%s"%(d,m,y)
    link="https://www.youtube.com/watch?v="+vid
    rows.append([str(n),title,"Vídeo (YouTube)",fmt,prog,link,data,tema,sub,"","",res,"",hms(dur),transc(vid)])

# CSV
with open(os.path.join(BASE,"Indexacao_PODCAST_INFORMEMP.csv"),"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(HEADER); w.writerows(rows)
# TSV
with open(os.path.join(BASE,"Indexacao_PODCAST_INFORMEMP.tsv"),"w",encoding="utf-8",newline="") as f:
    f.write("\t".join(HEADER)+"\n")
    for r in rows: f.write("\t".join(c.replace("\t"," ").replace("\n"," ") for c in r)+"\n")
# XLSX
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
wb=Workbook(); ws=wb.active; ws.title="PODCAST, INFORMEMP"; ws.append(HEADER)
for c in ws[1]:
    c.font=Font(bold=True,color="FFFFFF"); c.fill=PatternFill("solid",fgColor="2F5496"); c.alignment=Alignment(vertical="center",wrap_text=True)
for r in rows: ws.append(r)
for i,wd in enumerate([5,55,16,16,20,42,12,26,34,20,20,60,20,14,34],1):
    ws.column_dimensions[get_column_letter(i)].width=wd
ws.freeze_panes="A2"
wb.save(os.path.join(BASE,"Indexacao_PODCAST_INFORMEMP.xlsx"))

from collections import Counter
prog=Counter(r[4] for r in rows)
print("TOTAL:",len(rows))
print("intervalo datas:", rows[-1][6], "->", rows[0][6])
for k,v in sorted(prog.items(),key=lambda x:-x[1]): print("  %-30s %d"%(k,v))
tr=Counter("txt" if r[14].startswith("transcricoes/") else ("sem" if r[14]=="Sem legenda disponível" else "pend") for r in rows)
print("transcrição:",dict(tr))
