"""Importação semântica e auditável de quadros lógicos. Não grava MDB."""
from __future__ import annotations
from dataclasses import dataclass, asdict, replace
from collections import defaultdict
from hashlib import sha256
from io import BytesIO, StringIO
from math import isfinite, isclose
import csv, json, re, unicodedata
from .excel_reader import read_excel


def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',str(s or '')).encode('ascii','ignore').decode().lower()))

# código, rótulo, unidade canônica, tipo, regra de consolidação, aliases
SPECS = {
 'JOBS': ('Empregos diretos','empregos','acompanhamento','sum',['empregos diretos','empregos diretos gerados pelo projeto']),
 'BENEFICIARIES': ('Pessoas beneficiadas','pessoas','acompanhamento','sum',['numero de pessoas beneficiadas','pessoas beneficiadas']),
 'ANNUAL_TRAFFIC': ('Volume anual de tráfego','veículos/ano','entrada derivada','sum',['volume de trafego','volume anual de trafego','trafego anual','volume anual']),
 'AADT': ('VMD total','veículos/dia','entrada derivada','sum',['vmd','vmda','aadt','volume medio diario','volume medio diario anual']),
 'LOS': ('Nível de serviço','classe','resultado','none',['nivel de servico','los']),
 'IRI': ('IRI','m/km','entrada potencial','weighted',['indice de irregularidade longitudinal iri','indice de irregularidade longitudinal','irregularidade longitudinal','iri']),
 'VOC': ('Custo operacional de transporte','R$/veíc.','resultado','weighted',['custos operacional de transporte nos trechos de rodovias contemplados na operacao','custo operacional de transporte','custos operacionais de transporte','voc']),
 'SPEED': ('Velocidade média','km/h','resultado','weighted',['velocidade media','velocidade operacional']),
 'TRAVEL_TIME': ('Tempo de viagem','min','resultado','weighted',['tempo de viagem','tempo de percurso']),
 'HEAVY_SHARE': ('Veículos de carga','%','entrada complementar','weighted',['variacao no volume de veiculos de carga no trecho considerando os beneficios gerados pela obra','percentual de veiculos de carga','percentual de veiculos pesados','veiculos de carga']),
 'MAINT_COST': ('Custo de manutenção','R$/(veíc.dia)','resultado','weighted',['custo de manutencao']),
 'ISS': ('Arrecadação ISS','R$ mil','acompanhamento','sum',['arrecadacao iss','arrecadacao de iss']),
 'ISS_CHANGE': ('Variação da arrecadação ISS','%','acompanhamento','ratio',['variacao da arrecadacao iss']),
 'CO2': ('Emissão de CO2','toneladas','resultado','sum',['emissao de co2']),
 'TIRES': ('Reaproveitamento de pneus inservíveis','toneladas','acompanhamento','sum',['reaproveitamento de pneus inserviveis para obras com cauq borracha','reaproveitamento de pneus inserviveis']),
 'PAVED_KM': ('Implantação e pavimentação','km','acompanhamento','sum',['implantacao e pavimentacao de rodovias','pavimentacao de rodovias','extensao pavimentada']),
 'RESTORED_KM': ('Restauração','km','acompanhamento','sum',['restauracao de rodovias','extensao restaurada']),
}
UNITS={'JOBS':['empregos'],'BENEFICIARIES':['pessoas'],'ANNUAL_TRAFFIC':['veiculos','veiculos ano','veic ano'],'AADT':['veiculos dia','veic dia','vmd'],'LOS':['classe'],'IRI':['m km'],'VOC':['r veic','r veiculo'],'SPEED':['km h'],'TRAVEL_TIME':['minutos','min'],'HEAVY_SHARE':[],'MAINT_COST':['r veic dia','r veiculo dia'],'PAVED_KM':['km'],'RESTORED_KM':['km']}
UNITS.update({'ISS':['r x 1 000 00','r mil'],'ISS_CHANGE':[],'CO2':['toneladas','toneladas co2 equivalente'],'TIRES':['toneladas','toneladas pneus aro 13 equivalentes']})
ALIASES={a:k for k,s in SPECS.items() for a in s[4]}

def label_key(s):
    # O sobrescrito 1 do arquivo original é um rodapé, não parte do indicador.
    return norm(re.sub(r'(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]|(?<=[A-Za-zÀ-ÿ])1)$', '', str(s or '').strip()))

def code_for(label, overrides=None):
    key=label_key(label)
    return (overrides or {}).get(key, ALIASES.get(key,'UNKNOWN'))

def valid_unit(code, unit, formula=''):
    if code in ('HEAVY_SHARE','ISS_CHANGE'): return str(unit).strip() in ('%','％')
    if code=='ANNUAL_TRAFFIC' and norm(unit)=='veiculos':
        return 'anual' in norm(formula)
    return norm(unit) in UNITS.get(code,[])

def number(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v): return None
    return float(v)

@dataclass(frozen=True)
class Record:
    sheet:str; road:str; title:str; consolidated:bool; code:str; label:str; unit:str
    scenario:str; year:int; value:object; cell:str; source:str; description:str; formula:str
    status:str; note:str=''; raw:object=None; origin:str='Excel'; kind:str=''; category:str=''; logic:str=''; layout:str=''
    def asdict(self): return asdict(self)


def col_num(c):
    n=0
    for x in c: n=n*26+ord(x)-64
    return n

def rows_of(cells):
    rows=defaultdict(dict)
    for addr,v in cells.items():
        m=re.fullmatch(r'([A-Z]+)(\d+)',addr)
        if m: rows[int(m[2])][m[1]]=v
    return dict(sorted(rows.items()))


def header(row):
    result={}; refs={}
    for c,v in row.items():
        t=norm(v)
        if t in ('indicador','indicadores'): result['label']=c
        elif t in ('unidade','unidade de medida'): result['unit']=c
        elif t in ('formula','metodologia','formula de calculo'): result['formula']=c
        elif t in ('fonte','fontes'): result['source']=c
        elif t.startswith('descricao do indicador'): result['description']=c
        elif t in ('rodovias','categoria','categoria estrategica'): result['category']=c
        elif t=='logica da intervencao': result['logic']=c
        else:
            year=re.search(r'\b(19\d\d|20\d\d|21\d\d)\b',t)
            # 'Situação Alvo' é a meta de projeto, não uma observação atual.
            # Normalizar aliases antes de verificar ambiguidade.
            aliases={'base':'BASE','projeto':'PROJETO','alvo':'PROJETO','atual':'ATUAL'}
            kinds={aliases[k] for k in t.split() if k in aliases}
            if year and len(kinds)==1: refs[c]=(next(iter(kinds)),int(year[1]))
            elif t in ('situacao base','situacao projeto','situacao atual','situacao alvo'):
                refs[c]=(aliases[t.split()[-1]],None)
    if len(set(refs.values())) != len(refs): raise ValueError('Referências duplicadas no cabeçalho.')
    return result,refs


def detect(excel):
    if excel.has_sheet('Características das rodovias') and excel.has_sheet('Taxas de crescimento e VMD'):
        return 'standard'
    for cells in excel.sheets.values():
        for row in rows_of(cells).values():
            h,r=header(row)
            if {'label','unit'}<=h.keys() and r: return 'logical'
    return 'unknown'


def missing_reference_years(excel):
    """Only candidate indicator headers; no year inferred from arbitrary cells."""
    missing=set(); evidence=defaultdict(set)
    for sheet,cells in excel.sheets.items():
        rows=rows_of(cells)
        for i,row in rows.items():
            h,refs=header(row)
            if not ({'label','unit'}<=h.keys() and refs): continue
            missing.update(sc for sc,y in refs.values() if y is None)
            if any(y is None for sc,y in refs.values()):
                for j in range(i+1,i+20):
                    body=rows.get(j,{})
                    desc=str(body.get(h.get('description',''),'') or '')
                    code=code_for(body.get(h['label']))
                    for line in desc.splitlines():
                        m=re.match(r'\s*(BASE|PROJETO|ATUAL)\s*:\s*(.*)',line,re.I)
                        if not m: continue
                        sc=m[1].upper(); content=m[2]
                        if code=='ANNUAL_TRAFFIC' and sc in ('BASE','PROJETO'):
                            evidence[sc].update(int(y) for y in re.findall(r'\b(?:19|20|21)\d{2}\b',content))
                        elif sc=='ATUAL' and 'arrecadacao' in norm(content):
                            evidence[sc].update(int(y) for y in re.findall(r'\d{1,2}/\d{1,2}/((?:19|20|21)\d{2})',content))
            break
    return {sc:next(iter(evidence[sc])) if len(evidence[sc])==1 else None for sc in ('BASE','PROJETO','ATUAL') if sc in missing}


def interpret(excel, overrides=None, reference_years=None):
    records=[]; warnings=[]; seen=set()
    errors={(x['aba'],x['celula']) for x in excel.formula_errors+excel.formulas_without_cache}
    for sheet,cells in excel.sheets.items():
        rows=rows_of(cells); candidate=None
        for i,row in rows.items():
            h,refs=header(row)
            if {'label','unit'}<=h.keys() and refs:
                candidate=(i,h,refs); break
        if not candidate:
            warnings.append(f'{sheet}: sem cabeçalho de indicadores/referências reconhecido.'); continue
        i,h,refs=candidate
        yearless=any(y is None for sc,y in refs.values())
        if yearless:
            supplied=reference_years or {}
            for sc,y in refs.values():
                if y is None and (type(supplied.get(sc)) is not int or not 1900<=supplied[sc]<=2199):
                    raise ValueError(f'{sheet}: confirme o ano da referência {sc} antes de importar.')
            refs={c:(sc,y if y is not None else supplied[sc]) for c,(sc,y) in refs.items()}
            if len(set(refs.values()))!=len(refs): raise ValueError(f'{sheet}: referências duplicadas após confirmação.')
        for c,v in rows[i].items():
            t=norm(v)
            if c not in refs and 'situacao' in t.split() and re.search(r'\b(?:19|20|21)\d{2}\b',t):
                warnings.append(f'{sheet}: referência não reconhecida em {c}{i}: {v!r}. Revise o cabeçalho antes de usar os dados.')
        title=' '.join(str(v) for j,row in rows.items() if j<i for v in row.values() if isinstance(v,str)) or sheet
        # primeiro código da rodovia no título: pode haver uma rodovia de entroncamento depois.
        road_match=re.search(r'\bSC\s*[-–]?\s*(\d{3})\b',title,re.I) or re.search(r'\bSC\s*[-–]?\s*(\d{3})\b',sheet,re.I)
        general=not road_match and ('geral' in norm(sheet).split() or 'programa' in norm(title).split())
        road='SC-'+road_match[1] if road_match else ('GERAL' if general else 'NÃO IDENTIFICADO')
        if not road_match and not general: warnings.append(f'{sheet}: rodovia não identificada; gravação bloqueada.')
        category=logic=''; previous_code=''; previous_formula=''; previous_row=i
        for j,row in rows.items():
            if j<=i: continue
            def get(k): return str(row.get(h.get(k,''),'') or '').strip()
            category=get('category') or category; logic=get('logic') or logic
            label=get('label'); unit=get('unit'); formula=get('formula'); desc=get('description'); source=get('source')
            if yearless:
                # O QL BNDES 2 é um bloco contíguo, seguido por notas e tabelas auxiliares.
                if j!=previous_row+1 or not unit: break
                if not label and previous_code=='ISS' and unit.strip()=='%':
                    label='Variação da arrecadação ISS'; formula=formula or previous_formula
                elif not label: break
                previous_row=j
            if not label:
                if (sheet,f"{h['label']}{j}") in errors: warnings.append(f'{sheet}: indicador sem cache na linha {j}; linha não interpretada.')
                continue
            code=code_for(label,overrides); spec=SPECS.get(code)
            previous_code=code; previous_formula=formula
            for c,(scenario,year) in refs.items():
                cell=f'{c}{j}'; raw=row.get(c); value=raw; note=''; status='válido'
                identity=(sheet,code if spec else label_key(label),scenario,year)
                if identity in seen: raise ValueError(f'{sheet}: indicador duplicado {label} / {scenario} {year}.')
                seen.add(identity)
                if (sheet,cell) in errors: value=None; status='erro de fórmula'; note='Recalcular e salvar no Excel.'
                elif raw is None or str(raw).strip() in ('','-','–','—','N/A','n/a'): value=None; status='ausente'
                elif not spec: status='não mapeado'; note='Mapeamento manual necessário.'
                elif not valid_unit(code,unit,formula): value=None; status='unidade incompatível'; note='Unidade não reconhecida; não converter automaticamente.'
                elif code=='LOS':
                    value=str(raw).strip().upper()
                    if value not in tuple('ABCDEF'): value=None; status='inválido'
                else:
                    value=number(raw)
                    if code in ('HEAVY_SHARE','ISS_CHANGE') and value is not None and (sheet,cell) in excel.percent_cells:
                        value*=100; note='Percentual formatado no Excel convertido de fração para pontos percentuais.'
                    if value is None or (value<0 and code!='ISS_CHANGE') or (code=='HEAVY_SHARE' and value>100) or (code=='IRI' and not .2<=value<=20):
                        value=None; status='inválido'; note='Valor fora da faixa ou não numérico.'
                if scenario=='ATUAL' and code=='HEAVY_SHARE' and re.search(r'ATUAL\s*:[^\n]*\b(19\d\d|20\d\d)\b',desc,re.I):
                    y=int(re.search(r'ATUAL\s*:[^\n]*?\b(19\d\d|20\d\d)\b',desc,re.I)[1]);
                    if y!=year: note+=f' Fonte atual refere-se a {y}, não {year}.'
                if yearless: note+=' Ano de referência atribuído/confirmado pelo operador; fontes individuais podem ter datas distintas.'
                if yearless and scenario=='ATUAL' and code=='ANNUAL_TRAFFIC' and not general: note+=' Volume estimado a nível de planejamento conforme descrição; confirmar ano e hipótese antes de usar.'
                if yearless and general and code in ('IRI','SPEED','TRAVEL_TIME','VOC','MAINT_COST','ISS_CHANGE'): note+=' QL Geral original: conferir método de consolidação; não utilizar como entrada de rede.'
                if scenario=='ATUAL' and code=='ANNUAL_TRAFFIC' and 'estimad' in norm(desc): note+=' Volume estimado; não equivale a contagem aferida.'
                if code=='IRI' and status=='válido': note+=' Indicador de trecho; confirmar aferição e seção, não replicar automaticamente.'
                if scenario=='PROJETO': note+=' Cenário de projeto; não é condição inicial.'
                records.append(Record(sheet,road,title,general,code,label,unit,scenario,year,value,cell,source,desc,formula,status,note.strip(),raw,'Excel',spec[2] if spec else 'desconhecido',category,logic,'BNDES2' if yearless else ''))
    if not records: raise ValueError('Não foram encontrados quadros lógicos interpretáveis.')
    return records,warnings


def usable(r): return r.status in ('válido','editado','calculado') and r.value is not None


def derive(records, days=365):
    if days not in (365,366): raise ValueError('Base anual deve ser 365 ou 366 dias.')
    explicit={(r.sheet,r.scenario,r.year) for r in records if r.code=='AADT'}
    return [replace(r,code='AADT',label='VMD derivado',unit='veículos/dia',value=r.value/days,
        status='calculado',note=f'Volume anual / {days}. '+r.note,origin='Conversão de unidade',kind='entrada derivada')
        for r in records if r.code=='ANNUAL_TRAFFIC' and usable(r) and (r.sheet,r.scenario,r.year) not in explicit]


def consolidate(records):
    """Método do QL Geral: soma ou ponderação pela extensão de PROJETO.
    Não confunde sumário de volumes com VMD de uma seção; faltantes não viram zero.
    """
    projects=sorted({r.sheet for r in records if not r.consolidated})
    lookup={(r.sheet,r.code,r.scenario,r.year):r for r in records if not r.consolidated and r.code!='UNKNOWN'}
    refs=sorted({(r.scenario,r.year) for r in records if not r.consolidated})
    # Peso fixo: extensão de implantação + restauração de PROJETO, não avanço atual.
    weights={}
    for s in projects:
        p=[r for r in records if r.sheet==s and r.scenario=='PROJETO' and r.code in ('PAVED_KM','RESTORED_KM')]
        if len(p)==2 and len({r.year for r in p})==1:
            if all(usable(r) for r in p): weights[s]=sum(r.value for r in p)
            elif all(r.layout=='BNDES2' for r in p) and any(usable(r) and r.value>0 for r in p) and all(usable(r) or (r.status=='ausente' and str(r.raw).strip() in ('-','–','—')) for r in p):
                weights[s]=sum(r.value for r in p if usable(r))
    result=[]
    bndes2=any(r.layout=='BNDES2' for r in records)
    present={r.code for r in records}
    for scenario,year in refs:
        for code,spec in SPECS.items():
            if code=='AADT' or (code in ('ISS','ISS_CHANGE','CO2','TIRES') and code not in present): continue
            rs=[lookup.get((s,code,scenario,year)) for s in projects]
            method=spec[3]; val=None; status='ausente'; note=''
            if bndes2 and code=='ISS_CHANGE':
                current=[lookup.get((s,'ISS',scenario,year)) for s in projects]
                base=[r for r in records if not r.consolidated and r.code=='ISS' and r.scenario=='BASE']
                if len(base)==len(projects) and all(usable(r) for r in base) and all(r and usable(r) for r in current) and sum(r.value for r in base)>0:
                    val=100*(sum(r.value for r in current)/sum(r.value for r in base)-1); status='calculado'; note='Variação percentual dos totais de ISS em relação à BASE, não soma de percentuais.'
                else: note='ISS BASE ou referência incompletos.'
            elif bndes2 and code in ('SPEED','TRAVEL_TIME','VOC','MAINT_COST'):
                volume=[lookup.get((s,'ANNUAL_TRAFFIC',scenario,year)) for s in projects]
                if all(r and usable(r) for r in rs+volume) and sum(r.value for r in volume)>0:
                    val=sum(r.value*v.value for r,v in zip(rs,volume))/sum(r.value for r in volume); status='calculado'; note='Ponderado pelo volume anual da mesma referência, conforme descrição do QL Geral.'
                else: note='Consolidação bloqueada: indicadores, unidades ou volumes incompletos.'
            elif method=='none': note='Sem parâmetro de consolidação no quadro original.'
            elif not all(r and usable(r) for r in rs): note='Consolidação bloqueada: dados faltantes ou inválidos.'
            elif method=='sum': val=sum(r.value for r in rs); status='calculado'; note='Soma dos projetos (sem deduplicação de beneficiários).'
            elif len(weights)==len(projects) and all(w>0 for w in weights.values()):
                val=sum(r.value*weights[r.sheet] for r in rs)/sum(weights.values()); status='calculado'; note='Ponderado pela extensão de projeto (pavimentação + restauração).' + (' No BNDES 2, hífen na modalidade alternativa é tratado como não aplicável somente para o peso, quando a outra extensão de projeto é positiva.' if bndes2 else '')
            else: note='Extensões de projeto insuficientes ou inválidas.'
            if code=='MAINT_COST' and val is not None: note+=' Metodologia ponderada inferida da fórmula original; revisar horizontes distintos.'
            result.append(Record('Consolidado recalculado','GERAL','Programa — consolidação recalculada',True,code,spec[0],spec[1],scenario,year,val,'','Consolidação',note,'',status,note,None,'Consolidação',spec[2]))
    return result


def edit_record(r, value, evidence):
    if r.consolidated or r.scenario!='ATUAL' or r.code not in SPECS: raise ValueError('Somente indicadores ATUAL individuais reconhecidos podem ser editados.')
    if not evidence.strip(): raise ValueError('Informe a fonte ou evidência da alteração.')
    if not valid_unit(r.code,r.unit,r.formula): raise ValueError('Unidade incompatível.')
    if r.code=='LOS':
        v=str(value).strip().upper()
        if v not in tuple('ABCDEF'): raise ValueError('Nível de serviço deve estar entre A e F.')
    else:
        v=number(value)
        if v is None or (v<0 and r.code!='ISS_CHANGE') or (r.code=='IRI' and not .2<=v<=20) or (r.code=='HEAVY_SHARE' and v>100): raise ValueError('Valor inválido.')
    return replace(r,value=v,status='editado',origin='Edição manual: '+evidence.strip(),note='Edição do operador; valor original preservado em raw.')


def add_reference(records, year):
    if not 1900<=year<=2199 or any(r.scenario=='ATUAL' and r.year==year for r in records): raise ValueError('Ano inválido ou referência ATUAL já existente.')
    latest=max((r.year for r in records if r.scenario=='ATUAL'),default=0)
    source=[r for r in records if r.scenario=='ATUAL' and r.year==latest and not r.consolidated]
    if not source: raise ValueError('Sem referência ATUAL a partir da qual criar nova estrutura.')
    return [*records,*[replace(r,year=year,value=None,raw=None,cell='',status='ausente',origin='Nova referência',source='',description='',note='Sem dado; preencher com fonte documentada.') for r in source]]


def compare_general(original,computed):
    look={(r.code,r.scenario,r.year):r for r in computed}
    out=[]
    for r in original:
        if not r.consolidated: continue
        c=look.get((r.code,r.scenario,r.year))
        if not c: continue
        a=number(r.value) if usable(r) else (number(r.raw) if r.layout=='BNDES2' and r.status=='inválido' else None); b=number(c.value) if usable(c) else None
        out.append({'Indicador':r.label,'Cenário':r.scenario,'Ano':r.year,'Original':a,'Recalculado':b,'Diferença':None if a is None or b is None else b-a,'Status':'Original inválido' if r.status=='inválido' else ('Não comparável' if a is None or b is None else ('Confere' if isclose(a,b,rel_tol=1e-8,abs_tol=1e-8) else 'Divergência'))})
    return out


def csv_bytes(records):
    s=StringIO(); writer=csv.DictWriter(s,fieldnames=list(Record.__dataclass_fields__)); writer.writeheader()
    for r in records:
        # neutraliza fórmulas quando o CSV for aberto no Excel
        writer.writerow({k:("'"+v if isinstance(v,str) and v[:1] in ('=','+','-','@','\t','\r') else v) for k,v in r.asdict().items()})
    return s.getvalue().encode('utf-8-sig')


def json_bytes(records,source,events,overrides,reference_years=None):
    return json.dumps({'schema':'hdm4-ql-0.4','sha256_origem':sha256(source).hexdigest(),'registros':[r.asdict() for r in records],'eventos':events,'aliases':overrides,'reference_years':reference_years or {}},ensure_ascii=False,indent=2,allow_nan=False).encode()
