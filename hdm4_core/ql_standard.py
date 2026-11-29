"""Overlay limitado a IRI BASE por seção; preserva o restante do XLSX original.
Não recalcula fórmulas. A cópia deve ser recalculada no Excel antes de reutilizar.
"""
from io import BytesIO
from zipfile import ZipFile
from pathlib import PurePosixPath
import re, xml.etree.ElementTree as ET
from .excel_reader import read_excel, MAIN, REL, PKG_REL
from .layout import discover_road_sections, ROAD
from .logical_frames import detect


def overlay_iri(template,road,changes):
    e=read_excel(template)
    if detect(e)!='standard': raise ValueError('O arquivo não é a planilha padrão HDM-4.')
    sections={r.id:r for r in discover_road_sections(e)}
    if not sections or any(not re.search(re.escape(road)+r'(?!\d)',r.title,re.I) for r in sections.values()): raise ValueError('A rodovia da planilha padrão não corresponde à rede selecionada.')
    vals={}
    for c in changes:
        if c.campo!='ROUGHNESS' or c.secao not in sections: raise ValueError('Seção ou campo sem correspondência na planilha padrão.')
        if not .2<=c.valor<=20: raise ValueError('IRI fora da faixa.')
        vals[sections[c.secao].base_col+'30']=c.valor
    if not vals: raise ValueError('Não há alterações.')
    out=BytesIO()
    with ZipFile(BytesIO(template)) as z:
        wb=ET.fromstring(z.read('xl/workbook.xml')); rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        paths={n.attrib['Id']:n.attrib['Target'] for n in rel.findall(f'{{{PKG_REL}}}Relationship')}
        sh=next(n for n in wb.findall(f'.//{{{MAIN}}}sheet') if n.attrib['name'].strip()==ROAD)
        target=paths[sh.attrib[f'{{{REL}}}id']].lstrip('/'); target=target if target.startswith('xl/') else 'xl/'+target
        if '..' in PurePosixPath(target).parts: raise ValueError('Caminho inválido.')
        xml=z.read(target).decode('utf-8')
        # Alterar exclusivamente o conteúdo <v> da célula numérica literal; sem
        # reserializar o documento, nem apagar caches das demais abas.
        for addr,value in vals.items():
            pattern=re.compile(r'(<c\b(?=[^>]*\br="'+re.escape(addr)+r'")[^>]*>)(.*?)(</c>)',re.S)
            def patch(m):
                if re.search(r'<f(?:\s|>)',m[2]) or not re.fullmatch(r'\s*<v>[^<]*</v>\s*',m[2]) or re.search(r'\bt="(?!n")',m[1]): raise ValueError(f'{addr}: célula não é número literal; edição cancelada.')
                return m[1]+re.sub(r'<v>[^<]*</v>',f'<v>{value:.12g}</v>',m[2])+m[3]
            xml,n=pattern.subn(patch,xml)
            if n!=1: raise ValueError(f'{addr}: célula não encontrada ou ambígua.')
        with ZipFile(out,'w') as dest:
            for info in z.infolist(): dest.writestr(info,xml.encode('utf-8') if info.filename==target else z.read(info.filename))
    result=out.getvalue(); check=read_excel(result)
    for addr,val in vals.items():
        if check.cell(ROAD,addr)!=val: raise ValueError('Falha de verificação da planilha.')
    return result
