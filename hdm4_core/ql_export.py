"""Exportações tabulares; o arquivo original permanece intacto."""
from io import BytesIO
from .logical_frames import SPECS, usable, derive, consolidate, compare_general


def xlsx_bytes(records, original, events, days=365):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    w=Workbook(); w.remove(w.active)
    def sheet(name, headers, rows, widths):
        s=w.create_sheet(name); s.append(headers)
        for row in rows:
            s.append(row)
            for c in s[s.max_row]:
                if isinstance(c.value,str) and c.value.startswith(('=','+','-','@')): c.data_type='s'
                if isinstance(c.value,float): c.number_format='#,##0.000;[Red]-#,##0.000;0'
        for c in s[1]: c.fill=PatternFill('solid',fgColor='18365C'); c.font=Font(bold=True,color='FFFFFF'); c.alignment=Alignment(wrap_text=True,vertical='center')
        s.row_dimensions[1].height=32; s.freeze_panes='C2'; s.auto_filter.ref=s.dimensions
        for i,width in enumerate(widths,1): s.column_dimensions[get_column_letter(i)].width=width
        return s
    def wide(rs,name):
        refs=sorted({(r.scenario,r.year) for r in rs},key=lambda x:({'BASE':0,'PROJETO':1,'ATUAL':2}.get(x[0],3),x[1]))
        groups={}
        for r in rs: groups.setdefault((r.sheet,r.code,r.label,r.unit),{})[(r.scenario,r.year)]=r
        data=[]
        for (sh,code,label,unit),vals in groups.items():
            data.append([sh,label,unit,*[(vals[k].value if k in vals and usable(vals[k]) else (vals[k].raw if k in vals and name=='QL Geral original' and vals[k].status=='inválido' else None)) for k in refs]])
        return sheet(name,['Projeto','Indicador','Unidade',*[f'{s} {y}' for s,y in refs]],data,[35,65,18]+[18]*len(refs))
    computed=consolidate(records); all_rows=records+derive(records,days)+computed+derive(computed,days)
    wide([r for r in records if not r.consolidated]+[r for r in derive(records,days) if not r.consolidated],'Quadros individuais')
    wide(computed+derive(computed,days),'QL Geral recalculado')
    wide([r for r in original if r.consolidated],'QL Geral original')
    keys=['road','sheet','code','label','unit','scenario','year','value','status','kind','cell','source','description','formula','note','raw','origin','category','logic','layout']
    sheet('Base normalizada',keys,[[getattr(r,k) for k in keys] for r in all_rows],[15,34,23,52,18,14,12,18,23,24,12,24,75,55,75,18,45,24,40,20])
    cols=['Indicador','Cenário','Ano','Original','Recalculado','Diferença','Status']
    sheet('Conferência geral',cols,[[r.get(k) for k in cols] for r in compare_general(original,computed)],[55,15,12,20,20,20,24])
    sheet('Auditoria',['Evento','Detalhes'],[[str(i+1),str(e)] for i,e in enumerate(events)],[15,100])
    sheet('Leia-me',['Item','Descrição'],[['Escopo','Quadros e base normalizada; não é a planilha padrão SC-110 de cinco abas.'],['VMD',f'Volume anual dividido por {days}. Geral é soma dos projetos, não VMD de uma seção.'],['Consolidação','Conforme formato: BNDES 2 pondera velocidade/tempo/VOC/manutenção por volume, IRI por extensão e calcula variação ISS sobre totais. Formatos anteriores mantêm regras anteriores. Ausências não viram zero. LOS não consolidado.'],['Dados','Fonte original e alterações na base normalizada e na auditoria.'],['MDB','Somente IRI seccional confirmado pode ser escrito pelo fluxo específico do aplicativo.']],[25,100])
    out=BytesIO(); w.save(out); return out.getvalue()
