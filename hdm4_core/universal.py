"""Semantic study reader. Never recalculates Excel or infers missing values.
Known structure is identified by labels; unknown layouts are inventory-only.
"""
from dataclasses import dataclass, asdict
from collections import defaultdict
import re, csv, io, math
from .logical_frames import norm, rows_of
from .layout import col_num, to_col, valid_number, ROAD, TRAFFIC, VEHICLES
from .traffic_update import section_rows, indexed, base_profile, add_edit, allocate, nearest, num, integer

SEC = re.compile(r'^\s*S\s*0*(\d+)\s*([\'’′]?)\s*(?=$|[-–—:\s])',re.I)
ROAD_CODE = re.compile(r'\b(SC|BR)\s*[-–]?\s*(\d{3})\b',re.I)
PARAMS = {
 'LENGTH': ('Extensão', ['extensao','comprimento','extensao do trecho']),
 'ROUGHNESS': ('IRI', ['irregularidade iri','iri','irregularidade longitudinal','indice de irregularidade longitudinal iri']),
 'RAVEL_AREA': ('Desagregação', ['desgaste desagregacao','desagregacao']),
 'PHOLE_NUM': ('Panelas', ['panelas','numero de panelas']),
 'EDGEBREAK': ('Bordo quebrado', ['area de bordo quebrada','area de bordo quebrado']),
 'RUT_DEPTH': ('Trilhas de roda', ['media das trilhas de roda','media das flechas de trilhas de roda','afundamento de trilha de roda']),
 'CWAY_WIDTH': ('Largura da pista',['largura de pista','largura da pista']),
 'SHOULDER_WIDTH': ('Largura do acostamento',['largura do acostamento']),
 'MTLANES': ('Faixas',['numero de faixas de trafego','numero de faixas']),
 'ALTITUDE': ('Altitude',['altitude do terreno','altitude']),
 'CURVATURE': ('Curvacidade',['curvacidade']),
 'SPEED': ('Velocidade diretriz',['velocidade diretriz']),
 'RISE_FALL': ('Aclive/declive',['aclive declive']),
 'RISE_FALL_COUNT': ('Subidas/descidas',['numero de subidas e descidas']),
 'SUPERELEV': ('Superelevação',['superelevacao']),
 'CBR': ('CBR',['cbr']),
 'SURFACE': ('Superfície',['tipo de superficie']),
 'CRACKS_TOTAL': ('Trincas totais',['area total de trincas']),
 'CRACKS_WIDE': ('Trincas largas',['trincas largas']),
 'DEFLECTION': ('Deflexão',['deflexao']),
 'MATERIAL': ('Material',['material']), 'THICKNESS': ('Espessura',['espessura']),
}
ALIASES={a:k for k,(_,aliases) in PARAMS.items() for a in aliases}
CURRENT={'base','condicoes atuais','condicao atual','atual','situacao atual'}
FUTURE={'projeto','condicoes futuras','condicao futura','futura','situacao futura'}
VEH={'vl':'VL','on':'ON','von':'ON','vc1':'VC1','vc2':'VC2'}

def sid(v):
    m=SEC.match(str(v or '')); return 'S'+str(int(m[1]))+("'" if m[2] else '') if m else None

def roadcode(v):
    m=ROAD_CODE.search(str(v or '')); return m[1].upper()+'-'+m[2] if m else None

def sheet_name(excel, name):
    return next((s for s in excel.sheets if norm(s)==norm(name)),None)

def status(excel,s,a,v):
    if any(e['aba']==s and e['celula']==a for e in excel.formula_errors+excel.formulas_without_cache): return 'erro/sem cache'
    return 'ausente' if v is None or v=='' or v=='-' else 'lido'

def record(excel,s,a,**kw):
    v=excel.sheets[s].get(a)
    return dict(kw,aba=s,celula=a,valor=v,status=status(excel,s,a,v),percentual_excel=(s,a) in excel.percent_cells)

def columns(row): return sorted(row,key=col_num)

def parse_roads(excel):
    s=sheet_name(excel,ROAD)
    if not s:return [],[],['Aba de características não identificada.']
    rows=rows_of(excel.sheets[s]); options=[]
    for r,row in rows.items():
        heads=[(col_num(c),sid(v),str(v)) for c,v in row.items() if sid(v) and roadcode(v)]
        if not heads:continue
        for rr in range(r+1,r+4):
            hr=rows.get(rr,{})
            if any(norm(v) in CURRENT for v in hr.values()) and any(norm(v) in ('caracteristica da rodovia','caracteristicas da rodovia') for v in hr.values()):
                options.append((len(heads),r,rr,sorted(heads)));break
    if not options:return [],[],['Cabeçalhos de seções e condições não reconhecidos; use mapeamento assistido.']
    _,r,hr,heads=max(options,key=lambda t:t[0]); header=rows[hr]
    if len({x[1] for x in heads})!=len(heads):raise ValueError('Identificadores de seção duplicados.')
    anchors=[col_num(c) for c,v in header.items() if norm(v) in ('caracteristica da rodovia','caracteristicas da rodovia')]
    sections=[]; out=[]; warnings=[]
    for i,(col,id_,title) in enumerate(heads):
        end=heads[i+1][0] if i+1<len(heads) else max(col_num(c) for c in header)+1
        current=[col_num(c) for c,v in header.items() if col<=col_num(c)<end and norm(v) in CURRENT]
        future=[col_num(c) for c,v in header.items() if col<=col_num(c)<end and norm(v) in FUTURE]
        if len(current)!=1 or len(future)>1:
            warnings.append(f'{id_}: cabeçalho de condição ambíguo ou ausente.');continue
        anchor=max((a for a in anchors if a<current[0]),default=0)
        if not anchor: warnings.append(f'{id_}: coluna de parâmetros ausente.');continue
        base=to_col(current[0]); proj=to_col(future[0]) if future else None; lab=to_col(anchor); unit=to_col(anchor+1)
        sections.append(dict(secao=id_,rodovia=roadcode(title),descricao=title,cabecalho=f'{to_col(col)}{r}',atual=base,futura=proj))
        group=''; group_row=0; seen=set()
        for rr,row in rows.items():
            if rr<=hr:continue
            label=row.get(lab); n=norm(label)
            if n.startswith('observacao'):break
            if n in CURRENT|FUTURE or not n:
                other=[row.get(to_col(a)) for a in anchors if a<anchor]
                labels=[v for v in other if norm(v) in ('rodovia','geometria','revestimento','condicoes do pavimento') or norm(v).startswith('estrutura do pavimento')]
                if labels and len(set(map(norm,labels)))==1:label=labels[0];n=norm(label)
            if n in ('rodovia','geometria','revestimento','condicoes do pavimento') or n.startswith('estrutura do pavimento'):
                group=str(label);group_row=rr;continue
            code=ALIASES.get(n)
            if not code:continue
            for c,sc in ((base,'ATUAL'),(proj,'FUTURA')):
                if not c:continue
                key=(code,sc,group_row) if code in ('MATERIAL','THICKNESS') else (code,sc)
                rec=record(excel,s,f'{c}{rr}',secao=id_,rodovia=roadcode(title),grupo=group,linha_grupo=group_row,parametro=str(label),codigo=code,unidade=row.get(unit),cenario=sc,rotulo=f'{lab}{rr}')
                if key in seen:
                    rec['status']='ambíguo'; warnings.append(f'{id_}: {code} repetido em {rec["celula"]}.')
                    for old in out:
                        if old['secao']==id_ and old['codigo']==code and old['cenario']==sc and (code not in ('MATERIAL','THICKNESS') or old['linha_grupo']==group_row):old['status']='ambíguo'
                seen.add(key); out.append(rec)
    return sections,out,warnings

def year_header(v):
    if valid_number(v) and int(v)==v and 1900<=v<=2200:return int(v),'SERIE_NORMAL'
    n=norm(v); m=re.search(r'\b(19\d\d|20\d\d|21\d\d)\b',n)
    if not m:return None
    if 'sem obra' in n or 'variacao' in n:return int(m[1]),'SEM_OBRA'
    if 'com obra' in n or 'novo' in n:return int(m[1]),'COM_OBRA'
    return None

def veh(v):return VEH.get(norm(v))

def parse_traffic(excel,sections):
    s=sheet_name(excel,TRAFFIC)
    if not s:return [],[],[],['Aba de tráfego não identificada.']
    rows=rows_of(excel.sheets[s]); series=[]; rates=[]; summary=[]; warnings=[]; seen=set(); ids={x['secao'] for x in sections}
    for r,row in rows.items():
        for c in columns(row):
            sec=sid(row[c]);
            if not sec:continue
            labels=[veh(rows.get(r+i,{}).get(c)) for i in range(1,5)]
            if set(labels)!=set(VEHICLES):continue
            if sec in seen: raise ValueError(f'Bloco de tráfego duplicado: {sec}.')
            seen.add(sec)
            if sec not in ids:warnings.append(f'{sec}: bloco de tráfego sem seção geométrica correspondente.')
            for vc in columns(row):
                h=year_header(row[vc])
                if col_num(vc)<=col_num(c) or not h:continue
                year,scenario=h; values={lab:rows.get(r+i,{}).get(vc) for i,lab in enumerate(labels,1)}; total=rows.get(r+5,{}).get(vc)
                valid=all(valid_number(v) and v>=0 for v in values.values()) and valid_number(total) and abs(sum(values.values())-total)<=.03 and norm(rows.get(r+5,{}).get(c))=='total'
                if not valid:warnings.append(f'{sec} {year} {scenario}: soma/valores inválidos em {vc}{r+1}:{vc}{r+5}.')
                series.append(dict(secao=sec,ano=year,cenario=scenario,**values,TOTAL=total,aba=s,origem=f'{vc}{r+1}:{vc}{r+5}',status='válido' if valid else 'inválido'))
    # Derived displacement: retain negative deltas, never write as absolute AADT.
    for sec in seen:
        for y in sorted({x['ano'] for x in series if x['secao']==sec}):
            a=[x for x in series if (x['secao'],x['ano'],x['cenario'])==(sec,y,'SEM_OBRA')];b=[x for x in series if (x['secao'],x['ano'],x['cenario'])==(sec,y,'COM_OBRA')]
            if len(a)==len(b)==1 and a[0]['status']==b[0]['status']=='válido':
                series.append(dict(secao=sec,ano=y,cenario='ATRAIDO_DESVIADO',**{k:b[0][k]-a[0][k] for k in (*VEHICLES,'TOTAL')},aba=s,origem=b[0]['origem']+' menos '+a[0]['origem'],status='derivado'))
    for sec in sorted(ids-seen):warnings.append(f'{sec}: sem bloco de tráfego próprio; nenhuma associação automática.')
    # Periods and four labeled vehicle rows, no fixed positions.
    for r,row in rows.items():
        periods={c:re.fullmatch(r'\s*(\d{4})\s*[/–-]\s*(\d{4})\s*',str(v)) for c,v in row.items()}; periods={c:m for c,m in periods.items() if m}
        if len(periods)<2:continue
        for labelcol in sorted({c for i in range(1,5) for c,v in rows.get(r+i,{}).items() if re.sub(r'[¹²³⁴]$','',str(v).strip()).lower() in VEH},key=col_num):
            labels=[veh(re.sub(r'[¹²³⁴]$','',str(rows.get(r+i,{}).get(labelcol,'')))) for i in range(1,5)]
            if set(labels)!=set(VEHICLES):continue
            for c,m in periods.items():
                for i,lab in enumerate(labels,1):
                    rec=record(excel,s,f'{c}{r+i}',classe=lab,inicio=int(m[1]),fim=int(m[2]),unidade='% a.a.')
                    rec['taxa_percentual']=rec['valor']*100 if valid_number(rec['valor']) and rec['percentual_excel'] else None
                    if rec['taxa_percentual'] is None:rec['status']='validar escala'
                    rates.append(rec)
    # Summary: find semantic header then group labels, stop on unlabelled slot.
    for r,row in rows.items():
        h={norm(v):c for c,v in row.items() if isinstance(v,str)}
        if not {'trecho','trafego','ano','total'}<=h.keys():continue
        tcol,scol,ycol,totalcol=[h[k] for k in ('trecho','trafego','ano','total')]
        classcols={}
        for c,v in row.items():
            n=norm(v)
            if n.startswith('vl '):classcols['VL']=c
            if n.startswith('on ') or n.startswith('von '):classcols['ON']=c
        for c,v in rows.get(r+1,{}).items():
            if veh(v):classcols[veh(v)]=c
        if set(classcols)!=set(VEHICLES):continue
        active=None
        for rr,rrw in rows.items():
            if rr<=r+1:continue
            title=rrw.get(tcol)
            if title is not None:
                active=sid(title)
            typ=norm(rrw.get(scol)); y=rrw.get(ycol)
            if not active or not valid_number(y) or not typ:continue
            scenario='ATRAIDO_DESVIADO' if 'atraido' in typ or 'desviado' in typ else 'COM_OBRA' if typ in ('projeto','total') else 'NORMAL' if typ.startswith(('normal','base')) else None
            if not scenario:continue
            values={k:rrw.get(c) for k,c in classcols.items()}; total=rrw.get(totalcol)
            valid=all(valid_number(v) and (v>=0 or scenario=='ATRAIDO_DESVIADO') for v in values.values()) and valid_number(total) and abs(sum(values.values())-total)<=.03
            matches=[x for x in series if x['secao']==active and x['ano']==int(y) and x['cenario'] in (('SEM_OBRA','SERIE_NORMAL') if scenario=='NORMAL' else (scenario,))]
            if scenario=='NORMAL' and any(x['cenario']=='SEM_OBRA' for x in matches):matches=[x for x in matches if x['cenario']=='SEM_OBRA']
            conflict=valid and len(matches)==1 and all(valid_number(matches[0][k]) for k in (*VEHICLES,'TOTAL')) and any(abs(matches[0][k]-values.get(k,total))>.03 for k in (*VEHICLES,'TOTAL'))
            if conflict:
                matches[0]['status']='conflito resumo'
                if scenario=='NORMAL':
                    for x in series:
                        if x['secao']==active and x['ano']==int(y) and x['cenario'] in ('SEM_OBRA','SERIE_NORMAL'):x['status']='conflito resumo'
                warnings.append(f'{active} {int(y)} {scenario}: divergência entre série ({matches[0]["origem"]}) e resumo (linha {rr}).')
            summary.append(dict(secao=active,ano=int(y),cenario=scenario,**values,TOTAL=total,aba=s,origem=f'linha {rr}',status='conflito série' if conflict else 'válido' if valid else 'inválido'))
        break
    return series,rates,summary,warnings

def inventory(excel):
    return [record(excel,s,a) for s,cells in excel.sheets.items() for a in sorted(cells,key=lambda a:(int(re.search(r'\d+',a)[0]),col_num(re.match(r'[A-Z]+',a)[0])))]

def economic_inventory(excel):
    out=[]
    for name in ('Dados Econômicos','Custos de Manutenção','Orçamento'):
        s=sheet_name(excel,name)
        if not s:continue
        rows=rows_of(excel.sheets[s]); header=None; group=''; ref=None
        for r,row in rows.items():
            if any(norm(v).startswith('referencia') for v in row.values() if isinstance(v,str)):
                ref=' | '.join(f'{c}{r}: {v}' for c,v in row.items());
            labels={norm(v):c for c,v in row.items() if isinstance(v,str)}
            labelcol=next((c for k,c in labels.items() if k in ('item','servico','discriminacao')),None)
            if labelcol:
                header=(r,labelcol,row.copy());continue
            if not header:continue
            rr,lc,h=header; label=row.get(lc)
            if not isinstance(label,str) or not label.strip():continue
            if len(row)==1:group=label;continue
            for c,v in row.items():
                if col_num(c)<=col_num(lc) or not valid_number(v):continue
                out.append(record(excel,s,f'{c}{r}',grupo=group,parametro=label,cabecalho=h.get(c),referencia=ref,unidade=row.get(next((k for k,w in h.items() if norm(w) in ('unid','unidade')),None))))
    return out

def interpret_study(excel):
    sections,road,w1=parse_roads(excel); traffic,rates,summary,w2=parse_traffic(excel,sections)
    return dict(sections=sections,road=road,traffic=traffic,rates=rates,summary=summary,economics=economic_inventory(excel),warnings=w1+w2,formula_errors=excel.formula_errors,uncached=excel.formulas_without_cache)

def is_legacy_sc110(excel):
    # Only the original exact layout uses the old fixed-cell write route.
    try:
        sections,road,w=parse_roads(excel)
        return bool(sections) and not w and all(x['rodovia']=='SC-110' and x['secao']==f'S{i+1}' and x['atual']==to_col(3+5*i) and x['futura']==to_col(4+5*i) for i,x in enumerate(sections)) and all(any(r['secao']==x['secao'] and r['codigo']==code and r['celula']==x['atual']+str(row) and r['cenario']=='ATUAL' for r in road) for x in sections for code,row in [('LENGTH',7),('ROUGHNESS',30),('RAVEL_AREA',31),('PHOLE_NUM',32),('EDGEBREAK',33),('RUT_DEPTH',34),('MTLANES',10),('ALTITUDE',15),('CURVATURE',13),('SUPERELEV',17),('CRACKS_TOTAL',29),('CWAY_WIDTH',8)])
    except Exception:return False

def manual_records(excel,mappings):
    if not isinstance(mappings,list) or len(mappings)>2000:raise ValueError('Mapeamento deve ser lista com até 2000 registros.')
    out=[];seen=set()
    for m in mappings:
        if not isinstance(m,dict) or not {'aba','celula','parametro','unidade','secao','cenario'}<=m.keys():raise ValueError('Mapeamento incompleto.')
        s=m['aba'];a=str(m['celula']).upper(); k=(s,a)
        if s not in excel.sheets or not re.fullmatch(r'[A-Z]{1,3}[1-9]\d{0,6}',a) or k in seen:raise ValueError('Aba/célula inválida ou duplicada.')
        seen.add(k);out.append(record(excel,s,a,secao=str(m['secao']),parametro=str(m['parametro']),unidade=str(m['unidade']),cenario=str(m['cenario']),codigo=ALIASES.get(norm(m['parametro']),'CUSTOM'),autorizacao='somente leitura'))
    return out

def exact_traffic_plan(sections,traffic,targets,mapping,year_mode,source,confirmed,reconcile):
    """Exact class values from one approved normal scenario, not a proportional estimate."""
    if not confirmed or not source.strip() or not targets:raise ValueError('Confirmação, fonte e seções obrigatórias.')
    if year_mode not in ('same','advance','scenario'):raise ValueError('Política temporal inválida.')
    if set(mapping)!=set(VEHICLES) or len(set(mapping.values()))!=4:raise ValueError('Mapeie as quatro classes para quatro IDs distintos.')
    by=section_rows(sections); indexed('TRAFFIC',traffic); edits=[]
    if len({t['secao'] for t in targets})!=len(targets):raise ValueError('Seções duplicadas no plano.')
    for target in targets:
        sec=target['secao']; ref=int(target['ano'])
        if target['status']!='válido' or target['cenario'] not in ('SERIE_NORMAL','SEM_OBRA'):raise ValueError('Somente tráfego normal/sem obra válido; conflitos e cenários com obra ficam bloqueados.')
        if sec not in by:raise ValueError(f'{sec}: seção não encontrada.')
        row=by[sec]; year,base,vals,allrows=base_profile(row,traffic,reconcile)
        if year_mode=='same' and year!=ref:raise ValueError(f'{sec}: ano do MDB difere da referência.')
        if year_mode=='advance' and (ref<year or len({r['YEAR'] for r in allrows})!=1):raise ValueError(f'{sec}: mudança de ano exige perfil único e referência não anterior.')
        if set(r['VEH_ID'] for r in base)!=set(mapping.values()) or len(base)!=4:raise ValueError(f'{sec}: perfil MDB não corresponde às quatro classes; nenhuma distribuição presumida.')
        values=[num(target[k],k) for k in VEHICLES]
        if min(values)<0 or abs(sum(values)-num(target['TOTAL'],'TOTAL'))>.03:raise ValueError('Volumes inválidos.')
        total=nearest(sum(values)); rounded=allocate(total,values) if total else [0]*4
        newyear=ref if year_mode=='advance' else year
        origin=f'{target["aba"]}!{target["origem"]} ({target["cenario"]} {ref}); {source}'
        add_edit(edits,'SECTIONS',row,'MT_AADT',total,origin);add_edit(edits,'SECTIONS',row,'AADT_YEAR',newyear,origin)
        for k,v in zip(VEHICLES,rounded):
            match=next(r for r in base if r['VEH_ID']==mapping[k]);add_edit(edits,'TRAFFIC',match,'AADT',v,origin);add_edit(edits,'TRAFFIC',match,'YEAR',newyear,origin)
    return edits

def csv_bytes(rows):
    if not rows:return b''
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),delimiter=';');w.writeheader()
    # Defuse spreadsheet formulas in arbitrary text fields.
    for r in rows:w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in r.items()})
    return f.getvalue().encode('utf-8-sig')
