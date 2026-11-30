"""Conservative, explicit section-level traffic plan for exported network MDBs."""
from dataclasses import dataclass, asdict
from math import isfinite, floor, isclose
from decimal import Decimal, ROUND_HALF_UP
from .logical_frames import derive, usable

KEYS={'SECTIONS':('SECT_ID',),'TRAFFIC':('SEC_ID','VEH_ID','VEH_CAT','YEAR_IDX')}
FIELDS={'SECTIONS':{'MT_AADT','AADT_YEAR','ROUGHNESS'},'TRAFFIC':{'AADT','YEAR'}}
@dataclass(frozen=True)
class Edit:
    table:str; key:dict; field:str; before:float; after:float; source:str
    def asdict(self): return asdict(self)

def num(v,label):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v): raise ValueError(f'{label}: valor numérico ausente/inválido ({v!r}).')
    return float(v)

def integer(v,label):
    x=num(v,label)
    if x!=int(x): raise ValueError(f'{label}: esperado inteiro.')
    return int(x)

def nearest(x): return int(Decimal(str(x)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def identity(table,row):
    try: k=tuple(row[c] for c in KEYS[table])
    except KeyError as e: raise ValueError(f'{table}: coluna de chave ausente: {e}') from e
    if any(v is None or isinstance(v,bool) or not isinstance(v,(str,int,float)) or (isinstance(v,str) and not v.strip()) or (isinstance(v,float) and not isfinite(v)) for v in k): raise ValueError(f'{table}: chave inválida {k}')
    return k

def indexed(table,rows):
    result={}
    for r in rows:
        k=identity(table,r)
        if k in result: raise ValueError(f'{table}: chave duplicada {k}; escrita bloqueada.')
        result[k]=r
    return result

def section_rows(sections):
    ix=indexed('SECTIONS',sections); result={str(k[0]):r for k,r in ix.items()}
    if len(result)!=len(ix) or len({s.casefold() for s in result})!=len(result): raise ValueError('SECT_ID ambíguo na rede.')
    if any('ID' in r for r in sections):
        ids=[integer(r.get('ID'),'SECTIONS.ID') for r in sections]
        if len(set(ids))!=len(ids) or min(ids)<=0: raise ValueError('SECTIONS.ID ausente, duplicado ou inválido.')
    return result

def vehicle_key(r): return (r['VEH_ID'],r['VEH_CAT'])

def base_profile(section,traffic,reconcile=False):
    sid=str(section['SECT_ID']); declared=integer(section.get('AADT_YEAR'),f'{sid} AADT_YEAR')
    # HDM-4 BNDES1: ID is the numeric export key, not the display SECT_ID.
    numeric='ID' in section
    link=integer(section['ID'],f'{sid} ID') if numeric else sid
    all_rows=[r for r in traffic if (r.get('SEC_ID')==link if numeric else str(r.get('SEC_ID'))==sid)]
    if not all_rows: raise ValueError(f'{sid}: nenhuma linha TRAFFIC com SEC_ID correspondente a {link!r}.')
    if numeric:
        # In the inspected export, cat 0 contains motorized volumes and cat 2/3 are zero.
        # Do not infer the meaning of other nonzero categories.
        if any(integer(r.get('VEH_CAT'),f'{sid} VEH_CAT') not in (0,2,3) for r in all_rows): raise ValueError(f'{sid}: categoria de tráfego desconhecida; mapeamento necessário.')
        other=[r for r in all_rows if r['VEH_CAT']!=0]
        if any(num(r.get('AADT'),f'{sid} AADT adicional')!=0 for r in other): raise ValueError(f'{sid}: categorias adicionais com tráfego não nulo; requer mapeamento específico.')
        all_rows=[r for r in all_rows if r['VEH_CAT']==0]
    if not all_rows: raise ValueError(f'{sid}: nenhum perfil motorizado.')
    years={integer(r.get('YEAR'),f'{sid} TRAFFIC.YEAR') for r in all_rows}
    year=declared
    if declared not in years:
        if not (numeric and reconcile and len(years)==1): raise ValueError(f'{sid}: AADT_YEAR={declared}, anos TRAFFIC={sorted(years)}. Reconciliação explícita necessária (somente perfil de ano único).')
        year=next(iter(years))
    base=[r for r in all_rows if r['YEAR']==year]
    if len({vehicle_key(r) for r in base})!=len(base): raise ValueError(f'{sid}: classes duplicadas no ano inicial.')
    vals=[num(r.get('AADT'),f'{sid} AADT') for r in base]
    total=num(section.get('MT_AADT'),f'{sid} MT_AADT')
    if min(vals)<0 or total<0: raise ValueError(f'{sid}: volume negativo.')
    if abs(sum(vals)-total)>max(1,1e-6*total) and not (numeric and reconcile and len(years)==1): raise ValueError(f'{sid}: soma TRAFFIC ({sum(vals):g}) difere de MT_AADT ({total:g}); reconciliação explícita necessária.')
    if sum(vals)<=0 or (total<=0 and not (numeric and reconcile)): raise ValueError(f'{sid}: não existe perfil positivo para distribuição proporcional.')
    return year,base,vals,all_rows

def proposal(sections,selected,target,original_totals=None):
    by=section_rows(sections)
    if not selected or len(set(selected))!=len(selected) or any(s not in by for s in selected): raise ValueError('Seleção de seções inválida.')
    lengths=[num(by[s].get('LENGTH'),f'{s} LENGTH') for s in selected]
    old=[num(original_totals[s] if original_totals is not None else by[s].get('MT_AADT'),f'{s} VMD original') for s in selected]
    if min(lengths)<=0 or min(old)<=0: raise ValueError('Extensões e VMD originais devem ser positivos.')
    if num(target,'VMD alvo')<=0: raise ValueError('VMD alvo deve ser positivo.')
    mean=sum(l*v for l,v in zip(lengths,old))/sum(lengths)
    return {s:nearest(v*target/mean) for s,v in zip(selected,old)}

def allocate(total,weights):
    if total<0 or int(total)!=total: raise ValueError('VMD deve ser inteiro não negativo.')
    if not weights:
        if total==0:return []
        raise ValueError('Grupo sem classes para alocar tráfego.')
    if total==0:return [0]*len(weights)
    if min(weights)<0 or sum(weights)<=0: raise ValueError('Grupo sem participação histórica positiva; forneça composição aferida em outro fluxo.')
    quotas=[total*w/sum(weights) for w in weights]; base=[floor(v) for v in quotas]
    for i in sorted(range(len(weights)),key=lambda i:(-(quotas[i]-base[i]),i))[:total-sum(base)]: base[i]+=1
    return base

def add_edit(edits,table,row,field,after,source):
    before=num(row.get(field),f'{table}.{field}'); after=num(after,f'{table}.{field}')
    if not isclose(before,after,rel_tol=0,abs_tol=1e-8): edits.append(Edit(table,dict(zip(KEYS[table],identity(table,row))),field,before,after,source))

def traffic_plan(sections,traffic,targets,heavy_classes=None,share=None,ref_year=None,year_mode='same',source='',confirmed=False,reconcile=False):
    """Only explicitly selected sections; exact links; one reference-year shift only if no other years exist."""
    if not confirmed or not source.strip(): raise ValueError('Confirmação e evidência da hipótese de tráfego obrigatórias.')
    if year_mode not in ('same','scenario','advance'): raise ValueError('Modo temporal inválido.')
    by=section_rows(sections); indexed('TRAFFIC',traffic)
    if not targets or any(s not in by for s in targets): raise ValueError('Seções desconhecidas ou não selecionadas.')
    if share is not None and (not 0<=num(share,'Carga %')<=100 or heavy_classes is None): raise ValueError('Informe percentual e classes de carga.')
    edits=[]; preview=[]
    for sid,target in targets.items():
        row=by[sid]; year,base,vals,all_rows=base_profile(row,traffic,reconcile)
        if ref_year is None: raise ValueError('Referência temporal obrigatória.')
        ref_year=integer(ref_year,'Ano de referência')
        if not 1900<=ref_year<=2199: raise ValueError('Ano de referência inválido.')
        if year!=ref_year and year_mode=='same': raise ValueError(f'{sid}: ano do MDB {year} difere da referência {ref_year}; escolha uma política temporal explícita.')
        if year!=ref_year and year_mode=='advance' and len(all_rows)!=len(base): raise ValueError(f'{sid}: múltiplos anos de tráfego; não é seguro alterar o ano inicial automaticamente.')
        total=integer(sum(vals) if reconcile and 'ID' in row else row['MT_AADT'],'VMD original (composição sem alteração de VMD)') if target is None else integer(target,'VMD novo')
        if not 0<total<=2_000_000: raise ValueError(f'{sid}: VMD fora da faixa.')
        heavy=[i for i,r in enumerate(base) if vehicle_key(r) in (heavy_classes or set())]
        other=[i for i in range(len(base)) if i not in heavy]
        if share is None: new=allocate(total,vals)
        else:
            if not heavy or not other: raise ValueError(f'{sid}: classifique ao menos uma classe de carga e uma de demais veículos.')
            ht=nearest(total*share/100); new=[0]*len(base)
            for inds,amount in ((heavy,ht),(other,total-ht)):
                for i,v in zip(inds,allocate(amount,[vals[j] for j in inds])): new[i]=v
        add_edit(edits,'SECTIONS',row,'MT_AADT',total,source)
        newyear=ref_year if year_mode=='advance' else year
        if newyear!=row['AADT_YEAR']: add_edit(edits,'SECTIONS',row,'AADT_YEAR',newyear,source)
        for r,v,old in zip(base,new,vals):
            add_edit(edits,'TRAFFIC',r,'AADT',v,source)
            if newyear!=year: add_edit(edits,'TRAFFIC',r,'YEAR',newyear,source)
            preview.append({'Seção':sid,'VEH_ID':r['VEH_ID'],'VEH_CAT':r['VEH_CAT'],'Ano anterior':year,'Ano novo':newyear,'VMD anterior':old,'VMD novo':v,'Carga':vehicle_key(r) in (heavy_classes or set()) if share is not None else None})
    return edits,preview

def iri_edits(sections,measurements,evidence,confirmed):
    if not confirmed or not evidence.strip() or not measurements: raise ValueError('IRI exige aferição e fonte por seção.')
    by=section_rows(sections); edits=[]
    for sid,v in measurements.items():
        if sid not in by or not .2<=num(v,f'{sid} IRI')<=20: raise ValueError('IRI inválido ou seção inexistente.')
        add_edit(edits,'SECTIONS',by[sid],'ROUGHNESS',v,evidence)
    return edits

def check_changes(before,after,edits):
    """Verify every row and scalar field in both tables; no unrelated modifications."""
    planned={}
    for e in edits:
        if e.table not in FIELDS or e.field not in FIELDS[e.table] or tuple(e.key)!=KEYS[e.table]: raise ValueError('Campo/chave não autorizado.')
        k=(e.table,tuple(e.key.values()),e.field)
        if k in planned: raise ValueError('Alteração duplicada.')
        planned[k]=e
    seen=set()
    for table,rows in before.items():
        old=indexed(table,rows); new=indexed(table,after[table])
        if old.keys()!=new.keys(): raise ValueError(f'{table}: chaves alteradas na gravação.')
        for k,r in old.items():
            rr=new[k]
            if r.keys()!=rr.keys(): raise ValueError(f'{table}: colunas alteradas.')
            for c,v in r.items():
                p=(table,k,c); e=planned.get(p); wanted=e.after if e else v
                if e: seen.add(p)
                actual=rr[c]
                ok=(isclose(float(wanted),float(actual),rel_tol=1e-7,abs_tol=1e-6) if e and isinstance(actual,(int,float)) else wanted==actual)
                if not ok: raise ValueError(f'{table} {k}.{c}: esperado {wanted!r}, lido {actual!r}.')
    if seen!=set(planned): raise ValueError('Nem todas as alterações foram verificadas.')

REFERENCE_SCENARIOS = ('ATUAL', 'PROJETO', 'BASE')

def reference_options(records, project):
    """Keep scenario and year together, including when years coincide.

    Default to the latest ATUAL when available, not a projected target.
    """
    refs={(r.scenario,r.year) for r in records if r.sheet==project and not r.consolidated and r.scenario in REFERENCE_SCENARIOS}
    return sorted(refs,key=lambda x:(REFERENCE_SCENARIOS.index(x[0]),-x[1]))

def reference(records,project,year,days=365,scenario='ATUAL'):
    if scenario not in REFERENCE_SCENARIOS: raise ValueError('Cenário de referência desconhecido.')
    allrows=records+derive(records,days)
    return {r.code:r for r in allrows if r.sheet==project and r.scenario==scenario and r.year==year and not r.consolidated and usable(r)}

