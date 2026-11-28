# -*- coding: utf-8 -*-
"""Classificador de assuntos por área da Tabela Unificada do CNMP (níveis altos).

Estratégia (após teste): o glossário do CNJ sozinho classifica mal textos
jornalísticos — é linguagem processual. Aqui o nome oficial da área (CNMP) é
mantido como rótulo, mas o reconhecimento usa um léxico curado do vocabulário
que realmente aparece nas notícias e falas, com pesos por especificidade.
Termos fortes (peso 3) são quase inequívocos; fracos (peso 1) só desempatam.
"""
import re, unicodedata

# c = código CNMP da área (nível 0) | d = nome oficial | forte/media/fraca = léxico
AREAS = [
 {"c":"9633","d":"Criança e Adolescente",
  "forte":"conselho tutelar,eca,estatuto da crianca,ato infracional,socioeducativ,acolhimento institucional,familia acolhedora,adocao,guarda de crianca,abuso sexual infantil,exploracao sexual,maio laranja,trabalho infantil,primeira infancia,fundo da infancia,fia,medida socioeducativa,internacao de adolescente,evasao escolar,conselheiro tutelar",
  "media":"crianca,criancas,adolescente,adolescentes,infancia,juventude,menor de idade,tutelar,pedofilia,bullying,creche",
  "fraca":"escola,estudante,aluno,jovem"},

 {"c":"12480","d":"Saúde",
  "forte":"sus,unidade de saude,hospital,upa,samu,leito,uti,vacina,vacinacao,medicamento,farmacia basica,saude mental,caps,vigilancia sanitaria,epidemi,surto,dengue,malaria,covid,pronto atendimento,maternidade,cirurgia,fila de espera,transplante,agente de saude,posto de saude,psiquiatric",
  "media":"saude,medico,medica,enfermag,paciente,tratamento,doenca,atendimento medico,consulta,exame",
  "fraca":"cuidado,prevencao,campanha"},

 {"c":"12775","d":"Educação",
  "forte":"escola,creche,matricula,merenda,transporte escolar,professor,rede municipal de ensino,rede estadual de ensino,ensino fundamental,ensino medio,educacao infantil,vaga escolar,fundeb,plano municipal de educacao,busca ativa escolar,alfabetizacao,biblioteca escolar,piso salarial do magisterio,educacao especial,libras",
  "media":"educacao,ensino,aluno,aluna,estudante,sala de aula,pedagogic,universidade,faculdade,curso",
  "fraca":"aprendizagem,formacao,capacitacao"},

 {"c":"10110","d":"Meio Ambiente",
  "forte":"desmatamento,area de preservacao,licenciamento ambiental,crime ambiental,fauna,flora,unidade de conservacao,poluicao,residuos solidos,lixao,aterro sanitario,saneamento,esgoto,recurso hidrico,igarape,ressaca,manguezal,garimpo,mineracao,queimada,ibama,imap,sema,pesca ilegal,supressao vegetal,rio amazonas,amazonia,bioma,cop30,cop 30,mudanca climatica,poluicao sonora",
  "media":"ambiental,meio ambiente,natureza,floresta,agua,rio,arvore,sustentabil,reciclagem",
  "fraca":"clima,verde,preservacao"},

 {"c":"9985","d":"Patrimônio Público e Administração",
  "forte":"improbidade,improbidade administrativa,patrimonio publico,licitacao,contrato administrativo,dispensa de licitacao,superfaturamento,desvio de recurso,prestacao de contas,tribunal de contas,concurso publico,nepotismo,servidor publico,folha de pagamento,transparencia publica,portal da transparencia,obra publica,convenio,emenda parlamentar,precatorio,teto de gastos,contratacao temporaria,acao civil publica por improbidade",
  "media":"prefeitura,prefeito,camara municipal,vereador,secretaria municipal,gestao publica,administracao publica,recurso publico,verba,fiscalizacao de contas",
  "fraca":"gestor,orcamento,contrato,servico publico"},

 {"c":"287","d":"Criminal",
  "forte":"homicidio,feminicidio,latrocinio,trafico de drogas,roubo,furto,estupro,denuncia criminal,juri,tribunal do juri,prisao preventiva,flagrante,inquerito policial,condenacao,pena privativa,execucao penal,presidio,iapen,penitenciaria,organizacao criminosa,gaeco,lavagem de dinheiro,milicia,arma de fogo,violencia domestica,lei maria da penha,medida protetiva,cavinp,assassinato,sequestro,extorsao,receptacao,operacao policial",
  "media":"crime,criminal,acusado,reu,vitima,delegacia,policia,investigacao,sentenca condenatoria,pena",
  "fraca":"seguranca publica,justica criminal"},

 {"c":"12734","d":"Assistência Social e Grupos Vulneráveis",
  "forte":"cras,creas,pessoa idosa,estatuto do idoso,pessoa com deficiencia,acessibilidade,bpc,beneficio de prestacao continuada,bolsa familia,cadastro unico,populacao em situacao de rua,abrigo,ilpi,casa de acolhimento,indigena,quilombola,comunidade tradicional,seguranca alimentar,fome,vulnerabilidade social,assistencia social,igualdade racial,lgbt,mulher vitima",
  "media":"idoso,deficiencia,inclusao,social,beneficio,familia carente,doacao,solidaria",
  "fraca":"apoio,acolhida,cidadania"},

 {"c":"1156","d":"Consumidor",
  "forte":"procon,direito do consumidor,codigo de defesa do consumidor,relacao de consumo,propaganda enganosa,cobranca indevida,tarifa,energia eletrica,fornecimento de energia,concessionaria,plano de saude,banco,instituicao financeira,juros abusivos,recall,produto vencido,preco abusivo,servico de telefonia,internet,fraude ao consumidor",
  "media":"consumidor,cliente,empresa,fornecedor,contrato de consumo,cobranca",
  "fraca":"produto,servico,compra"},

 {"c":"11428","d":"Eleitoral",
  "forte":"eleicao,eleicoes,eleitoral,tse,tre,urna eletronica,candidato,candidatura,propaganda eleitoral,voto,zona eleitoral,partido politico,coligacao,convencao partidaria,conduta vedada,compra de voto,captacao ilicita de sufragio,inelegibilidade,prestacao de contas eleitoral,minuto eleitoral,violencia politica de genero,pleito,diplomacao,mp eleitoral,defeso eleitoral",
  "media":"campanha eleitoral,eleitor,mandato,cargo eletivo",
  "fraca":"politica,democracia"},

 {"c":"899","d":"Cível e Família",
  "forte":"pensao alimenticia,alimentos,divorcio,uniao estavel,inventario,curatela,interdicao,usucapiao,despejo,dano moral,responsabilidade civil,contrato civil,heranca,paternidade,reconhecimento de paternidade,registro civil,casamento",
  "media":"familia,filho,conjuge,imovel,posse,indenizacao",
  "fraca":"civil,acordo"},

 {"c":"864","d":"Trabalho",
  "forte":"trabalho escravo,trabalho analogo,assedio moral,assedio sexual no trabalho,rescisao,fgts,salario atrasado,verba rescisoria,acidente de trabalho,insalubridade,mpt,ministerio publico do trabalho,carteira assinada,terceirizacao,jornada de trabalho,sindicato",
  "media":"trabalhador,emprego,empregado,salario,contratacao,servidor terceirizado",
  "fraca":"trabalho,funcionario"},

 {"c":"7724","d":"Registros Públicos",
  "forte":"cartorio,registro de imoveis,tabelionato,certidao de nascimento,registro tardio,sub registro,registro civil das pessoas naturais,serventia extrajudicial,averbacao,escritura publica",
  "media":"certidao,registro,documento oficial",
  "fraca":"documentacao"},

 {"c":"195","d":"Previdenciário",
  "forte":"inss,aposentadoria,rgps,rpps,previdencia,beneficio previdenciario,auxilio doenca,pensao por morte,regime proprio de previdencia,contribuicao previdenciaria,revisao de beneficio",
  "media":"previdenciario,segurado,aposentado",
  "fraca":"beneficio"},

 {"c":"14","d":"Tributário",
  "forte":"icms,iss,iptu,ipva,tributo,imposto,sonegacao fiscal,divida ativa,execucao fiscal,isencao tributaria,reforma tributaria,receita federal,imposto de renda,leao amigo",
  "media":"tributario,fiscal,arrecadacao,contribuinte",
  "fraca":"taxa,cobranca fiscal"},

 {"c":"930001","d":"Institucional (Área-Meio do MP)",
  "forte":"procurador geral de justica,pgj,colegio de procuradores,conselho superior do ministerio publico,corregedoria geral,ouvidoria do ministerio publico,posse de promotor,concurso do ministerio publico,cnmp,planejamento estrategico,resolucao do cnmp,sessao ordinaria do conselho,promotoria de justica,remocao,promocao na carreira,estagio no ministerio publico,rtv mp,canal do ministerio publico,semana institucional,aniversario do ministerio publico",
  "media":"ministerio publico do amapa,institucional,corregedoria,servidores do mp,membros do mp,promotor de justica,procurador de justica",
  "fraca":"evento,reuniao,capacitacao interna"},
]

def fold(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

def build_taxo(verbose=False):
    """Retorna [{c,d,t:[[termo,peso],...]}] — termos já normalizados."""
    out = []
    for a in AREAS:
        termos = []
        for campo, peso in (("forte", 6), ("media", 3), ("fraca", 1)):
            for t in a.get(campo, "").split(","):
                t = fold(t).strip()
                if t:
                    termos.append([t, peso])
        out.append({"c": a["c"], "d": a["d"], "t": termos})
    if verbose:
        print(f"áreas: {len(out)} | termos: {sum(len(a['t']) for a in out)}")
    return out

if __name__ == "__main__":
    t = build_taxo(verbose=True)
    for a in t:
        print(f"  {a['d']:42} {len(a['t'])} termos")
