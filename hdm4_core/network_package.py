"""Batch, all-or-nothing package. Original workspace and project MDBs untouched."""
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile,ZIP_DEFLATED
import json,csv,io
from .workspace import network_bytes
from .ql_mdb import matching_networks
from .mdb_bridge import apply_network_and_verify

def generate_batch(workspace,excel,items,events):
    if not items: raise ValueError('Nenhum projeto selecionado.')
    paths=[i['path'] for i in items]
    if len(paths)!=len(set(paths)): raise ValueError('MDB selecionado mais de uma vez.')
    out=BytesIO(); audit=[]; flat=[]
    # A saída só é publicada depois de TODAS as cópias verificadas.
    with ZipFile(out,'w',ZIP_DEFLATED) as z, TemporaryDirectory() as tmp:
        for n,item in enumerate(items):
            path=item['path']; road=item['road']; edits=item['edits']
            if path not in matching_networks(workspace,road): raise ValueError('MDB não corresponde à rodovia selecionada.')
            if not edits: raise ValueError(f'{road}: nenhuma alteração efetiva.')
            orig=network_bytes(workspace,path); p=Path(tmp)/f'network_{n}.mdb'; p.write_bytes(orig)
            result,after=apply_network_and_verify(p,item['before'],edits)
            modified=p.read_bytes()
            if orig==modified: raise ValueError(f'{road}: cópia não foi alterada.')
            name='Exports/'+PurePosixPath(path).stem+'_atualizado.mdb'
            z.writestr(name,modified)
            changes=[e.asdict() for e in edits]
            audit.append({'projeto':item['project'],'rodovia':road,'original':path,'saida':name,'sha256_original':sha256(orig).hexdigest(),'sha256_modificado':sha256(modified).hexdigest(),'politica':item['policy'],'alteracoes':changes,'driver':result,'antes':item['before'],'depois':after})
            for e in changes: flat.append({'rodovia':road,'tabela':e['table'],'chave':json.dumps(e['key'],ensure_ascii=False),'campo':e['field'],'antes':e['before'],'depois':e['after'],'origem':e['source']})
        report={'schema':'hdm4-network-0.5','data_utc':datetime.now(timezone.utc).isoformat(),'sha256_workspace':sha256(workspace).hexdigest(),'sha256_excel':sha256(excel).hexdigest(),'projetos':audit,'eventos':events,'objects_dat_idx_alterados':False,'mdbs_de_projeto_alterados':False}
        z.writestr('Auditoria/alteracoes.json',json.dumps(report,ensure_ascii=False,indent=2,default=str))
        f=io.StringIO(); w=csv.DictWriter(f,fieldnames=list(flat[0]),delimiter=';'); w.writeheader(); w.writerows(flat)
        z.writestr('Auditoria/alteracoes.csv',f.getvalue().encode('utf-8-sig'))
        z.writestr(('Entradas/Estudo_HDM4.xlsx' if any(i['project']=='Estudo semântico' for i in items) else 'Entradas/Quadros_logicos.xlsx'),excel)
        z.writestr('LEIA-ME.txt','PACOTE DE REDES PARA REIMPORTAÇÃO — NÃO É UM WORKSPACE NATIVO.\nBackup integral; reimporte cada rede na cópia de teste do HDM-4, confira seções, volumes por classe e datas, reexporte e compare com a auditoria. Revise os anos iniciais, vínculos, tráfego gerado/atraído e taxas dos projetos e cenários antes de simular. Nenhum projeto de restauração, RunData, objects.dat/idx, taxas ou parâmetros econômicos foi alterado.\n')
    return out.getvalue()
