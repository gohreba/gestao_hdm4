"""Vínculo explícito entre indicadores/levantamentos e registros reais SECTIONS."""
from __future__ import annotations
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime, timezone
from hashlib import sha256
import json,re
from .workspace import MAX_ZIP, MAX_EXTRACT
from .validation import PlannedChange, attach_old_values
from .logical_frames import number, usable, norm


# Aceitar apenas nomes de rede conhecidos, não qualquer MDB contendo a rodovia.
# Pavimentação/Restauração são exportações de projetos de análise, não Road Networks.
BNDES_PREFIX = r'(?:BNDES\s+\d{4}\s*[-–—]\s*)?'


def matching_networks(workspace, road):
    if not re.fullmatch(r'(?:SC|BR)-\d{3}',road): raise ValueError('Rodovia não identificada ou quadro consolidado.')
    if len(workspace)>MAX_ZIP: raise ValueError('ZIP acima do limite.')
    with ZipFile(BytesIO(workspace)) as z:
        infos=z.infolist()
        if len(infos)>3000 or sum(i.file_size for i in infos)>MAX_EXTRACT: raise ValueError('ZIP excede limites.')
        names=[i.filename for i in infos]
        if len(set(names))!=len(names): raise ValueError('ZIP possui nomes duplicados.')
        for name in names:
            p=PurePosixPath(name.replace('\\','/'))
            if p.is_absolute() or '..' in p.parts: raise ValueError('Caminho inseguro.')
        return [n for n in names if 'exports' in [p.lower() for p in PurePosixPath(n.replace('\\','/')).parts[:-1]] and n.lower().endswith('.mdb') and re.match(BNDES_PREFIX+re.escape(road)+r'(?!\d)',PurePosixPath(n.replace('\\','/')).name,re.I) and _jet_header(z,n)]


def _jet_header(z,name):
    with z.open(name) as f:
        return b'Standard Jet DB' in f.read(30)


_STOP = {'sc','br','trecho','entr','entroncamento','acesso','para','de','da','do',
         'das','dos','e','p','quadro','logico','bndes','rede','mdb','rodovia'}


def _place_words(value):
    return {w for w in norm(value).split() if len(w)>=3 and not w.isdigit() and w not in _STOP}


def project_networks(paths, road, project, title, shared_road=False):
    """Prevent a network from being assigned to a different stretch of the same road.

    Legacy names on a road with a single QL retain manual selection. For prefixed
    BNDES exports or shared roads require at least two distinct locality tokens
    from the worksheet name/title in the file name. Uncertain matches stay blocked.
    This is only a filename prefilter; SECTIONS inspection remains mandatory.
    """
    words=_place_words(project+' '+title)
    result=[]
    for path in paths:
        name=PurePosixPath(path.replace('\\','/')).stem
        prefixed=not name.casefold().startswith(road.casefold())
        if not shared_road and not prefixed:
            result.append(path); continue
        suffix=re.sub('^'+BNDES_PREFIX+re.escape(road),'',name,flags=re.I)
        if len(words & _place_words(suffix))>=2:
            result.append(path)
    return result


def iri_plan(record, rows, measurements, confirmed, evidence):
    """Só grava dados aferidos por seção e aprovados como condição inicial.
    measurements: {SECT_ID: IRI}; um único IRI agregado nunca é distribuído.
    """
    if record.consolidated or record.code!='IRI' or record.scenario=='PROJETO': raise ValueError('Apenas referência BASE/ATUAL individual de IRI.')
    if not confirmed or not evidence.strip(): raise ValueError('Confirmação e fonte do levantamento obrigatórias.')
    if not measurements: raise ValueError('Informe pelo menos uma seção.')
    ids=[str(r.get('SECT_ID','')).strip() for r in rows]
    if not all(ids) or len(set(x.casefold() for x in ids))!=len(ids): raise ValueError('SECT_ID ausente ou duplicado no MDB.')
    changes=[]
    for sec,value in measurements.items():
        if sec not in ids: raise ValueError(f'Seção desconhecida: {sec}')
        v=number(value)
        if v is None or not .2<=v<=20: raise ValueError(f'IRI inválido para {sec}.')
        origin=f'{record.sheet}!{record.cell or "nova referência"} ({record.scenario} {record.year}); aferição seccional: {evidence.strip()}'
        changes.append(PlannedChange(sec,'ROUGHNESS','IRI — condição inicial',origin,v,'m/km',.2,20))
    return attach_old_values(changes,rows)


def ql_package(original,modified,path,source,changes,bridge,record,history):
    edits=[c for c in changes if c.status=='alterar']
    if not edits or bridge.get('alterados')!=len(edits) or not bridge.get('ok') or original==modified: raise ValueError('Atualização não comprovada.')
    if any(c.campo!='ROUGHNESS' for c in changes): raise ValueError('Escopo de escrita não autorizado.')
    report={'schema':'hdm4-ql-mdb-0.4','data_utc':datetime.now(timezone.utc).isoformat(),'arquivo_original':path,'sha256_original':sha256(original).hexdigest(),'sha256_modificado':sha256(modified).hexdigest(),'sha256_excel':sha256(source).hexdigest(),'referencia':record.asdict(),'alteracoes':[c.asdict() for c in changes],'driver':bridge,'objects_dat_idx_alterados':False,'eventos':history}
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('Exports/'+PurePosixPath(path).stem+'_atualizado.mdb',modified)
        z.writestr('Entradas/Quadros_logicos.xlsx',source)
        z.writestr('Auditoria/alteracoes.json',json.dumps(report,ensure_ascii=False,indent=2))
        z.writestr('LEIA-ME.txt','PACOTE PARA REIMPORTAÇÃO, NÃO WORKSPACE NATIVO.\nFaça backup integral, importe o MDB na rede correta em cópia de teste, confira SECT_ID e ROUGHNESS, reexporte e valide antes de executar o HDM-4. Não substitua objects.dat/idx. Tráfego e demais campos não foram alterados.\n')
    return out.getvalue()
