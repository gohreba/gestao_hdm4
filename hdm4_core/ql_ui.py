"""Interface Streamlit do fluxo Quadros Lógicos, separado da entrada legada."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import csv, io, json
from .logical_frames import *
from .ql_export import xlsx_bytes
from .ql_mdb import matching_networks, iri_plan, ql_package
from .ql_standard import overlay_iri
from .workspace import network_bytes
from .mdb_bridge import snapshot, update_and_verify


def render_ql(st,tabs,excel_bytes,excel,workspace_file):
    step1,stepmap,step2,stepdiag,step3,stepref,stepql=tabs
    h=sha256(excel_bytes).hexdigest(); state=st.session_state
    if state.get('ql_hash')!=h:
        state['ql_hash']=h; state['ql_aliases']={}; state['ql_events']=[]; state['ql_records']=None; state['ql_pkg']=None; state['ql_snap']=None
    aliases=state['ql_aliases']
    try: original,warnings=interpret(excel,aliases)
    except Exception as e:
        with step1: st.error(str(e))
        return
    if state['ql_records'] is None: state['ql_records']=original
    records=state['ql_records']
    with step1:
        st.success('Formato reconhecido: Quadros Lógicos / indicadores por referência.')
        a,b,c=st.columns(3); a.metric('Projetos',len({r.sheet for r in records if not r.consolidated})); b.metric('Registros',len(records)); c.metric('Valores ausentes',sum(r.status=='ausente' for r in records))
        st.caption('O ZIP HDM-4 é opcional para visualizar, editar e exportar quadros; obrigatório somente para inspecionar e atualizar MDB.')
        for w in warnings: st.warning(w)
        st.info('Use as abas 2 e 3 para interpretação e conferência, 7 para atualizar quadros, 4 e 5 para MDB. A aba 6 continua disponível no formato padrão.')
    with stepmap:
        st.subheader('Dicionário semântico e mapeamento')
        st.caption('O cabeçalho, os nomes e as unidades são reconhecidos independentemente da posição. O vínculo ao campo físico do MDB é outra etapa.')
        st.dataframe([{'Código':k,'Indicador':s[0],'Unidade':s[1],'Natureza':s[2],'Consolidação':s[3],'Aliases':', '.join(s[4])} for k,s in SPECS.items()],hide_index=True,use_container_width=True)
        unknown=sorted({r.label for r in original if r.code=='UNKNOWN'})
        if unknown:
            st.warning('Indicadores não reconhecidos. Mapeie apenas após conferir o significado e a unidade.')
            label=st.selectbox('Indicador original',unknown,key='ql_unknown'); code=st.selectbox('Variável interna',list(SPECS),format_func=lambda x:SPECS[x][0],key='ql_code')
            if st.button('Salvar equivalência e reinterpretar',key='ql_add_alias'):
                if state['ql_events']: st.error('Exporte e recarregue o arquivo antes de alterar o dicionário após edições.')
                else:
                    trial={**aliases,label_key(label):code}
                    try:
                        new,_=interpret(excel,trial)
                        state['ql_aliases']=trial; state['ql_records']=new; st.rerun()
                    except Exception as e: st.error(str(e))
        else: st.success('Todos os indicadores do formato foram identificados.')
        st.download_button('Exportar dicionário adicional (JSON)',json.dumps(aliases,ensure_ascii=False,indent=2),file_name='HDM4_aliases.json',key='ql_dict_download')
        aliases_file=st.file_uploader('Importar dicionário adicional (JSON)',type=['json'],key='ql_alias_upload')
        if aliases_file and st.button('Aplicar dicionário',key='ql_apply_dict'):
            try:
                if state['ql_events']: raise ValueError('Não substitua o dicionário após editar registros.')
                if len(aliases_file.getvalue())>100000: raise ValueError('Dicionário muito grande.')
                d=json.loads(aliases_file.getvalue());
                if not isinstance(d,dict) or any(not isinstance(k,str) or v not in SPECS for k,v in d.items()): raise ValueError('Dicionário inválido.')
                d={label_key(k):v for k,v in d.items()}; new,_=interpret(excel,d)
                state['ql_aliases']=d; state['ql_records']=new; st.rerun()
            except Exception as e: st.error(str(e))
    projects=sorted({r.sheet for r in records if not r.consolidated}); days=365
    with step2:
        st.subheader('Conferência das informações normalizadas')
        days=st.radio('Base anual para converter volume em VMD', [365,366],horizontal=True,key='ql_days',help='O Excel de referência utiliza 365 dias inclusive em 2024. Altere somente se a fonte exigir.')
        all_data=records+derive(records,days)
        sheet=st.selectbox('Projeto / quadro',sorted({r.sheet for r in records}),key='ql_filter_sheet'); refs=sorted({(r.scenario,r.year) for r in all_data if r.sheet==sheet}); ref=st.selectbox('Referência',refs,format_func=lambda x:f'{x[0]} {x[1]}',key='ql_filter_ref')
        selected=[r for r in all_data if r.sheet==sheet and (r.scenario,r.year)==ref]
        st.dataframe([{'Indicador':r.label,'Valor':r.value,'Unidade':r.unit,'Tipo':r.kind,'Situação':r.status,'Origem':r.cell,'Alerta':r.note} for r in selected],hide_index=True,use_container_width=True)
        for r in selected:
            if r.note or not usable(r): st.caption(f'{r.label} · {r.cell}: {r.note or r.status}')
        st.warning('VMD total e participação de carga não definem VMD por classe/seção. A extensão executada não substitui LENGTH. Resultados operacionais e valores ausentes não são gravados no MDB.')
        st.download_button('Baixar base normalizada (CSV)',csv_bytes(all_data),file_name='HDM4_Base_Normalizada.csv',key='ql_csv')
    with stepql:
        st.subheader('Quadros Lógicos · atualização e consolidação')
        st.caption('Edições e referências são armazenadas na sessão; exporte o histórico antes de sair.')
        if not projects: st.error('Não há projetos individuais.'); return
        project=st.selectbox('Projeto individual',projects,key='ql_edit_project')
        rs=[r for r in records if r.sheet==project]; years=sorted({r.year for r in rs if r.scenario=='ATUAL'})
        def pivot(data):
            out={}
            for r in data:
                k=(r.code,r.label,r.unit); row=out.setdefault(k,{'Indicador':r.label,'Unidade':r.unit}); row[f'{r.scenario} {r.year}']=r.value if usable(r) else None
            return list(out.values())
        st.dataframe(pivot(rs+derive(rs,days)),hide_index=True,use_container_width=True)
        with st.expander('Cadastrar referência anual',expanded=False):
            year=int(st.number_input('Novo ano ATUAL',min_value=1900,max_value=2199,value=min(2199,max(years,default=2026)+1),step=1,key='ql_new_year'))
            if st.button('Cadastrar referência vazia',key='ql_add_year'):
                try:
                    state['ql_records']=add_reference(records,year); state['ql_events'].append({'type':'reference','year':year}); st.rerun()
                except Exception as e: st.error(str(e))
        if years:
            yr=st.selectbox('Ano para atualização',years,index=len(years)-1,key='ql_edit_year'); editable=[r for r in rs if r.scenario=='ATUAL' and r.year==yr and r.code in SPECS]
            if editable:
                r=st.selectbox('Indicador a preencher / revisar',editable,format_func=lambda v:f'{v.label} ({v.unit})',key='ql_edit_record')
                if r.code=='LOS': v=st.selectbox('Novo nível de serviço',list('ABCDEF'),key='ql_edit_los')
                else: v=st.number_input('Novo valor (unidade original)',value=float(r.value) if usable(r) and number(r.value) is not None else None,step=0.01,key=f'ql_value_{h[:8]}_{project}_{yr}_{r.code}')
                evidence=st.text_input('Fonte, relatório ou evidência do novo valor',key='ql_edit_evidence')
                if st.button('Registrar atualização',key='ql_save_value'):
                    try:
                        new=edit_record(r,v,evidence); state['ql_records']=[new if item==r else item for item in records]; state['ql_events'].append({'type':'edit','sheet':r.sheet,'code':r.code,'year':r.year,'before':r.value,'value':new.value,'evidence':evidence}); st.rerun()
                    except Exception as e: st.error(str(e))
            with st.expander('Importar resultados apurados (CSV)',expanded=False):
                st.caption('CSV UTF-8: sheet,code,year,value,evidence. Use exatamente os nomes/códigos da base normalizada. Apenas ATUAL; não executa o HDM-4.')
                st.download_button('Modelo de importação CSV', 'sheet,code,year,value,evidence\n',file_name='HDM4_Resultados_modelo.csv',key='ql_csv_template')
                upload=st.file_uploader('Resultados apurados',type=['csv'],key='ql_results_upload')
                if upload and st.button('Validar e incorporar resultados',key='ql_import_results'):
                    try:
                        if len(upload.getvalue())>1_000_000: raise ValueError('Arquivo acima de 1 MB.')
                        trial=list(records); ev=[]; seen=set()
                        for item in csv.DictReader(io.StringIO(upload.getvalue().decode('utf-8-sig'))):
                            key=(item['sheet'],item['code'],int(item['year']))
                            if key in seen: raise ValueError(f'Duplicado: {key}')
                            seen.add(key); matches=[r for r in trial if (r.sheet,r.code,r.year)==key and r.scenario=='ATUAL' and not r.consolidated]
                            if len(matches)!=1: raise ValueError(f'Referência inexistente ou ambígua: {key}')
                            r=matches[0]; value=item['value'] if r.code=='LOS' else float(item['value']); new=edit_record(r,value,item['evidence']); trial[trial.index(r)]=new; ev.append({'type':'edit','sheet':r.sheet,'code':r.code,'year':r.year,'before':r.value,'value':new.value,'evidence':item['evidence']})
                        if not ev: raise ValueError('Nenhum resultado recebido.')
                        state['ql_records']=trial; state['ql_events'].extend(ev); st.rerun()
                    except Exception as e: st.error('Importação cancelada integralmente: '+str(e))
        st.divider(); st.subheader('Quadro lógico geral')
        computed=consolidate(records); st.dataframe(pivot(computed+derive(computed,days)),hide_index=True,use_container_width=True)
        st.caption('Regra do arquivo original: soma dos projetos ou ponderação pela extensão de projeto. Nível de serviço não é consolidado. Pessoas beneficiadas são somadas sem deduplicação; dados ausentes não são zero.')
        with st.expander('Comparação com o QL Geral original'):
            st.dataframe(compare_general(original,computed),hide_index=True,use_container_width=True)
        st.download_button('Baixar Excel de quadros lógicos atualizados',xlsx_bytes(records,original,state['ql_events'],days),file_name='HDM4_Quadros_Logicos_Atualizados.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='ql_export_xlsx')
        st.download_button('Baixar histórico auditado (JSON)',json_bytes(records,excel_bytes,state['ql_events'],aliases),file_name='HDM4_QL_Historico.json',mime='application/json',key='ql_export_json')
        hist=st.file_uploader('Restaurar histórico da mesma planilha (JSON)',type=['json'],key='ql_hist_upload')
        if hist and st.button('Restaurar histórico',key='ql_restore'):
            try:
                if len(hist.getvalue())>5_000_000: raise ValueError('Histórico acima de 5 MB.')
                data=json.loads(hist.getvalue());
                if data.get('schema')!='hdm4-ql-0.4' or data.get('sha256_origem')!=h: raise ValueError('Histórico incompatível com a planilha de origem.')
                d=data.get('aliases',{});
                if not isinstance(d,dict) or any(not isinstance(k,str) or v not in SPECS for k,v in d.items()): raise ValueError('Aliases inválidos.')
                trial,_=interpret(excel,d); ev=data['eventos'];
                if not isinstance(ev,list) or len(ev)>10000: raise ValueError('Eventos inválidos.')
                for e in ev:
                    if e['type']=='reference': trial=add_reference(trial,int(e['year']))
                    elif e['type']=='edit':
                        matches=[r for r in trial if r.sheet==e['sheet'] and r.code==e['code'] and r.year==e['year'] and r.scenario=='ATUAL' and not r.consolidated]
                        if len(matches)!=1: raise ValueError('Evento não corresponde à referência.')
                        r=matches[0]; trial[trial.index(r)]=edit_record(r,e['value'],e['evidence'])
                    else: raise ValueError('Evento desconhecido.')
                state['ql_records']=trial; state['ql_events']=ev; state['ql_aliases']=d; st.rerun()
            except Exception as e: st.error(str(e))
    with stepref: st.info('Para referências monetárias detalhadas de frota/manutenção, carregue a planilha padrão SC-110 na aba 1.')
    # A inspeção é opcional; gravação usa somente o fluxo ROUGHNESS validado anteriormente.
    with stepdiag:
        st.subheader('Vincular uma rede exportada do HDM-4')
        if not workspace_file:
            st.info('Carregue o ZIP do workspace na aba 1 para esta etapa.');
            with step3: st.info('O pacote MDB requer o workspace original.')
            return
        ws=workspace_file.getvalue(); wsh=sha256(ws).hexdigest(); road_project=st.selectbox('Projeto para o MDB',projects,key='ql_mdb_project'); road=next(r.road for r in records if r.sheet==road_project)
        try: paths=matching_networks(ws,road)
        except Exception as e: st.error(str(e)); return
        if not paths: st.warning(f'Nenhuma rede exportada com prefixo {road} encontrada no ZIP.'); return
        path=st.selectbox('MDB de rede',paths,key='ql_mdb_path'); token=sha256((h+wsh+path+road_project).encode()).hexdigest()
        if st.button('Inspecionar SECTIONS',key='ql_inspect'):
            try:
                with TemporaryDirectory() as temp:
                    p=Path(temp)/'network.mdb'; p.write_bytes(network_bytes(ws,path)); obj=snapshot(p,'SECTIONS',allow_download=True)
                state['ql_snap']={'token':token,'rows':obj['rows']}; state['ql_pkg']=None
            except Exception as e: state['ql_snap']=None; state['ql_pkg']=None; st.error(str(e))
        snap=state.get('ql_snap'); rows=snap['rows'] if snap and snap['token']==token else []
        if rows: st.dataframe(rows,hide_index=True,use_container_width=True)
        else: st.info('Inspecione o MDB para listar as seções reais.')
    with step3:
        st.subheader('Pacote de atualização MDB — IRI por seção')
        if not rows: st.info('Inspecione a tabela SECTIONS na aba 4.'); return
        choices=[r for r in records if r.sheet==road_project and r.code=='IRI' and r.scenario!='PROJETO']
        if not choices: st.warning('Nenhum indicador IRI BASE/ATUAL disponível.'); return
        r=st.selectbox('Referência do levantamento',choices,format_func=lambda v:f'{v.scenario} {v.year} · IRI do quadro: {v.value if usable(v) else "ausente"}',key='ql_iri_reference')
        st.warning('O IRI do quadro é agregado. Não é automaticamente replicado. Informe o IRI efetivamente aferido de cada SECT_ID, com evidência; confirme que corresponde à condição inicial do modelo.')
        ids=[str(x.get('SECT_ID','')).strip() for x in rows if x.get('SECT_ID') is not None and x.get('ROUGHNESS') is not None]
        sel=st.multiselect('Seções a atualizar',ids,default=[],key=f'ql_iri_sections_{token[:10]}'); measures={}
        for sec in sel:
            val=st.number_input(f'{sec} — novo IRI medido (m/km)',min_value=.2,max_value=20.,value=None,step=.1,key=f'ql_iri_{token[:10]}_{r.scenario}_{r.year}_{sec}')
            measures[sec]=val
        evidence=st.text_input('Evidência seccional (levantamento, data, extensão, responsável)',key=f'ql_iri_evidence_{token[:10]}'); confirm=st.checkbox('Confirmo a rede, os IDs, a aferição por seção e a condição inicial da análise.',key=f'ql_iri_confirm_{token[:10]}')
        plan=[]
        if confirm and sel:
            try: plan=iri_plan(r,rows,measures,confirm,evidence)
            except Exception as e: st.warning(str(e))
        if plan: st.dataframe([c.asdict() for c in plan],hide_index=True,use_container_width=True)
        pid=sha256(json.dumps([token,r.asdict(),[c.asdict() for c in plan],state['ql_events']],sort_keys=True,ensure_ascii=False).encode()).hexdigest(); eligible=bool(plan and any(c.status=='alterar' for c in plan))
        if st.button('Gerar pacote MDB auditado',disabled=not eligible,key='ql_build_pkg'):
            try:
                orig=network_bytes(ws,path)
                with TemporaryDirectory() as tmp:
                    p=Path(tmp)/'updated.mdb'; p.write_bytes(orig); result=update_and_verify(p,plan); modified=p.read_bytes()
                state['ql_pkg']={'id':pid,'data':ql_package(orig,modified,path,excel_bytes,plan,result,r,state['ql_events'])}; st.success('MDB gravado em cópia e reaberto para verificação.')
            except Exception as e: state['ql_pkg']=None; st.error('Pacote não gerado: '+str(e))
        pkg=state.get('ql_pkg')
        if eligible and pkg and pkg['id']==pid: st.download_button('Baixar pacote para reimportação',pkg['data'],file_name=f'{road}_HDM4_Importacao.zip',mime='application/zip',key='ql_pkg_download')

        with st.expander('Exportar cópia da planilha padrão com os IRI aprovados'):
            st.caption('Opcional: usa o modelo padrão original carregado pelo operador, sem inventar dados ausentes. Somente células BASE de IRI por seção são alteradas. Abra, recalcule e salve no Excel antes de importar; selecione apenas ROUGHNESS no fluxo padrão.')
            tmpl=st.file_uploader('Planilha padrão da mesma rodovia (.xlsx)',type=['xlsx'],key='ql_overlay_template')
            if tmpl and eligible:
                try:
                    out=overlay_iri(tmpl.getvalue(),road,plan)
                    st.download_button('Baixar planilha padrão atualizada',out,file_name=f'{road}_Planilha_Padrao_IRI.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='ql_overlay_download')
                except Exception as e: st.error(str(e))
