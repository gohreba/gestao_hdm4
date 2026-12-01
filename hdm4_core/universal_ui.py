"""New study route, deliberately independent of legacy SC-110 fixed coordinates."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from .universal import interpret_study, inventory, manual_records, csv_bytes, exact_traffic_plan, PARAMS, VEHICLES
from .ql_mdb import matching_networks
from .workspace import network_bytes
from .mdb_bridge import network_snapshot
from .traffic_update import section_rows, base_profile, iri_edits, num
from .network_package import generate_batch
from .layout import valid_number

def json_bytes(v):return json.dumps(v,ensure_ascii=False,indent=2,default=str).encode('utf-8')

def render_universal(st,tabs,excel_bytes,excel,workspace_file):
    step1,stepmap,step2,stepdiag,step3,stepref,stepql=tabs
    token=sha256(excel_bytes+(workspace_file.getvalue() if workspace_file else b'')).hexdigest()[:20]
    state=st.session_state
    if state.get('universal_token')!=token:
        state['universal_token']=token;state['universal_snap']=None;state['universal_pkg']=None
    try: result=interpret_study(excel)
    except Exception as exc:
        with step1:st.error('Interpretação semântica não concluída: '+str(exc));st.info('Inventário disponível sem autorização de gravação.')
        result=dict(sections=[],road=[],traffic=[],rates=[],summary=[],economics=[],warnings=[str(exc)],formula_errors=excel.formula_errors,uncached=excel.formulas_without_cache)
    secs=result['sections']; road=result['road']; traffic=result['traffic']; warnings=result['warnings']; ids=[r['secao'] for r in secs]
    roads=list(dict.fromkeys(r['rodovia'] for r in secs)); lengths={r['secao']:r['valor'] for r in road if r['codigo']=='LENGTH' and r['cenario']=='ATUAL' and r['status']=='lido' and r['unidade']=='km' and valid_number(r['valor'])}
    def table(rows,key):
        if rows:
            st.dataframe(rows,hide_index=True,use_container_width=True,height=350)
            st.download_button('Baixar CSV · '+key,csv_bytes(rows),key='u_csv_'+token+key,file_name=key+'.csv',mime='text/csv')
        else: st.info('Nenhum registro reconhecido neste grupo.')
    with step1:
        st.success('Formato reconhecido: estudo HDM-4 por cabeçalhos e indicadores.' if secs else 'Modo de inventário e mapeamento assistido (formato não reconhecido).')
        a,b,c,d=st.columns(4);a.metric('Seções',len(secs));b.metric('Rodovias',len(roads));c.metric('Extensão cadastrada',f'{sum(lengths.values()):.3f} km' if lengths else '—');d.metric('Blocos de tráfego',len({t['secao'] for t in traffic}))
        table(secs,'secoes');st.caption('Extensão total da rede cadastrada; não equivale necessariamente à extensão da obra.')
        if warnings:st.warning(f'{len(warnings)} alerta(s) de interpretação. Veja a aba 3.')
        if not workspace_file:st.info('O Excel pode ser analisado isoladamente. Para atualizar MDBs, carregue o ZIP da rede correspondente.')
        st.download_button('Baixar interpretação completa (JSON)',json_bytes(result),file_name='HDM4_Estudo_Interpretado.json',mime='application/json')
    with stepmap:
        st.subheader('Dicionário semântico e rastreabilidade')
        st.info('As células são identificadas por cabeçalho, seção, condição e rótulo. Reconhecimento não autoriza escrita.')
        section=st.selectbox('Filtrar seção',['Todas']+ids,key='u_filter'+token)
        condition=st.selectbox('Condição',['Todas','ATUAL','FUTURA'],key='u_condition'+token)
        table([r for r in road if (section=='Todas' or section==r['secao']) and (condition=='Todas' or condition==r['cenario'])],'parametros_rodoviarios')
        with st.expander('Dicionário de equivalências'):
            st.dataframe([dict(codigo=k,parametro=v[0],aliases=', '.join(v[1])) for k,v in PARAMS.items()],hide_index=True)
        with st.expander('Inventário integral de células (inclusive não mapeadas)'):
            selected=st.selectbox('Aba',list(excel.sheets),key='u_raw'+token)
            table([r for r in inventory(excel) if r['aba']==selected],'inventario_celulas')
        st.subheader('Mapeamento assistido de formato desconhecido')
        st.caption('Cadastre associações explícitas para leitura, exporte o modelo JSON e reaplique em planilhas com a mesma estrutura. Nenhum mapeamento manual é autorizado a gravar MDB.')
        mk='u_manual_'+token
        if mk not in state:state[mk]=[]
        upl=st.file_uploader('Restaurar modelo de mapeamento JSON',type=['json'],key='u_mapfile'+token)
        if upl and st.button('Restaurar associações',key='u_restore'+token):
            try:
                if len(upl.getvalue())>2_000_000:raise ValueError('Arquivo excede 2 MB.')
                data=json.loads(upl.getvalue());manual_records(excel,data);state[mk]=data
            except Exception as e:st.error(str(e))
        a,b,c=st.columns(3);sh=a.selectbox('Aba de origem',list(excel.sheets),key='u_ms'+token);cell=b.text_input('Célula de valor',key='u_mc'+token,placeholder='C30');par=c.text_input('Parâmetro',key='u_mp'+token,placeholder='IRI')
        a,b,c=st.columns(3);section=a.text_input('Seção / objeto',key='u_msec'+token);unit=b.text_input('Unidade original',key='u_mu'+token);cond=c.text_input('Condição / ano',key='u_mcond'+token)
        if st.button('Adicionar associação',key='u_add'+token):
            try:
                if not all(x.strip() for x in (cell,par,section,cond)):raise ValueError('Preencha célula, parâmetro, objeto e condição.')
                data=state[mk]+[dict(aba=sh,celula=cell.upper(),parametro=par,unidade=unit,secao=section,cenario=cond)];manual_records(excel,data);state[mk]=data
            except Exception as e:st.error(str(e))
        if state[mk]:
            table(manual_records(excel,state[mk]),'mapeamento_assistido');st.download_button('Exportar modelo de mapeamento JSON',json_bytes(state[mk]),file_name='HDM4_Mapeamento_Assistido.json',key='u_map_export'+token)
            if st.button('Limpar associações',key='u_clear'+token):state[mk]=[];st.rerun()
    with step2:
        st.subheader('Conferência de tráfego, condições e inconsistências')
        if warnings:
            for w in warnings:st.warning(w)
        if any(r['codigo']=='ROUGHNESS' and str(r['unidade']).strip()!='m/km' for r in road):st.warning('Unidade do IRI diferente de m/km no arquivo: confira a unidade real antes de atualizar. Nenhuma conversão automática.')
        st.write('Série anual, cenários sem/com obra e diferenças derivadas (veíc./dia).')
        years=sorted({t['ano'] for t in traffic});year=st.selectbox('Ano para visualização',['Todos']+years,key='u_viewyear'+token)
        table([t for t in traffic if year=='Todos' or t['ano']==year],'trafego_cenarios')
        with st.expander('Quadro-resumo informado (independente da série)'):table(result['summary'],'trafego_resumo')
        with st.expander('Taxas de crescimento por período',expanded=True):table(result['rates'],'taxas_crescimento')
        with st.expander(f'Erros de fórmula ({len(result["formula_errors"])}) / fórmulas sem cache ({len(result["uncached"])})'):
            table(result['formula_errors']+result['uncached'],'erros_excel');st.caption('O Excel não é recalculado. Valores ausentes e erros não são substituídos por zero.')
    with stepref:
        st.subheader('Referências econômicas e custos — inventário semântico')
        st.info('Os valores e cabeçalhos originais são inventariados para revisão. Ainda não há associação homologada com VEHICLES, Works ou orçamento para o novo formato. O cadastro histórico monetário do padrão SC-110 permanece disponível no fluxo legado.')
        table(result['economics'],'economia_manutencao_orcamento')
    with stepql:st.info('Carregue o Excel de Quadros Lógicos para acessar o fluxo completo de indicadores e consolidação da v0.5.2.')
    with step3:
        st.caption('A atualização requer uma rede correspondente inspecionada na aba 4.')
    with stepdiag:
        st.subheader('Seleção dinâmica do MDB de rede')
        if not workspace_file or not secs:
            st.info('Para inspecionar uma rede, carregue um workspace e uma planilha com seções reconhecidas.');return
        ws=workspace_file.getvalue(); paths={}
        try:
            for r in roads:
                for p in matching_networks(ws,r):paths[p]=r
        except Exception as e:st.error(str(e));return
        if not paths:
            st.warning('Nenhum MDB de rede com nome de rodovia reconhecido (direto ou com prefixo BNDES + ano). Exporte a rede correta no HDM-4.');return
        path=st.selectbox('MDB de rede (confira a rede completa, não somente a rodovia do nome)',list(paths),key='u_path'+token)
        if st.button('Inspecionar rede (SECTIONS e TRAFFIC)',key='u_inspect'+token):
            state['universal_snap']=None;state['universal_pkg']=None
            try:
                with TemporaryDirectory() as tmp:
                    mdb=Path(tmp)/'network.mdb';mdb.write_bytes(network_bytes(ws,path)); data=network_snapshot(mdb,('SECTIONS',),allow_download=True)
                    try:data.update(network_snapshot(mdb,('TRAFFIC',)))
                    except Exception as e:st.warning('TRAFFIC indisponível: '+str(e))
                state['universal_snap']={'path':path,'data':data}
            except Exception as e:st.error('Inspeção não concluída: '+str(e))
        snap=state['universal_snap']
        if not snap or snap['path']!=path:st.info('Inspecione o MDB para habilitar a comparação.');return
        data=snap['data']
        for name,rs in data.items():
            with st.expander(name,expanded=name=='SECTIONS'):table(rs,'mdb_'+name)
    token=token+sha256(path.encode()).hexdigest()[:10]
    with step3:
        st.subheader('Atualização seletiva do estudo semântico')
        st.warning('Somente IRI de condição inicial e volumes normais por classe podem ser propostos nesta rota. Com obra, desvio, taxas, demais parâmetros técnicos e econômicos permanecem somente para conferência. Teste em cópia.')
        try:by=section_rows(data['SECTIONS'])
        except Exception as e:st.error(str(e));return
        links=[]
        for r in secs:
            old=by.get(r['secao']); L=lengths.get(r['secao']); oldL=old.get('LENGTH') if old else None
            ok=old is not None and valid_number(L) and valid_number(oldL) and abs(L-oldL)<=.01
            links.append(dict(secao=r['secao'],rodovia=r['rodovia'],extensao_excel=L,extensao_mdb=oldL,nome_mdb=old.get('SECT_NAME') if old else None,correspondencia='candidata' if ok else 'bloqueada'))
        st.dataframe(links,hide_index=True,use_container_width=True)
        eligible=[r['secao'] for r in links if r['correspondencia']=='candidata']
        selected=st.multiselect('Seções com ID e extensão coincidentes',eligible,key='u_sel'+token+sha256(path.encode()).hexdigest()[:8])
        do_iri=st.checkbox('Atualizar IRI inicial/atual',key='u_iri'+token)
        do_tr=st.checkbox('Atualizar tráfego normal por classe (não inclui desvio/com obra)',key='u_tr'+token,disabled='TRAFFIC' not in data)
        evidence=st.text_area('Fonte, data e justificativa da atualização',key='u_evid'+token)
        confirmed=st.checkbox('Confirmei a rede, os nomes e extensões das seções e a condição inicial do estudo em cópia de teste.',key='u_confirm'+token)
        edits=[];ready=bool(selected and (do_iri or do_tr) and evidence.strip() and confirmed);policy=dict(secoes=selected,iri=do_iri,trafego=do_tr,fonte=evidence)
        before={'SECTIONS':data['SECTIONS']}
        if do_iri:
            rows=[r for r in road if r['codigo']=='ROUGHNESS' and r['cenario']=='ATUAL' and r['secao'] in selected and r['status']=='lido' and valid_number(r['valor'])]
            st.dataframe(rows,hide_index=True,use_container_width=True)
            unit=st.checkbox('Confirmei na fonte técnica que os números do IRI estão em m/km, inclusive se o rótulo Excel disser mm/km.',key='u_unit'+token)
            if not unit or len(rows)!=len(selected):ready=False;st.warning('IRI sem unidade confirmada ou ausente em seção selecionada.')
            elif ready:
                try:edits+=iri_edits(data['SECTIONS'],{r['secao']:r['valor'] for r in rows},evidence+'; '+ '; '.join(r['secao']+': '+r['aba']+'!'+r['celula'] for r in rows),True)
                except Exception as e:ready=False;st.error(str(e))
        if do_tr:
            before['TRAFFIC']=data['TRAFFIC'];reconcile=st.checkbox('Aprovo reconciliação explícita do cadastro SECTIONS com o perfil motorizado TRAFFIC (somente onde permitido).',key='u_reconcile'+token)
            choices=sorted({(r['ano'],r['cenario']) for r in traffic if r['cenario'] in ('SERIE_NORMAL','SEM_OBRA') and r['status']=='válido'})
            if not choices:ready=False;st.warning('Nenhum cenário normal válido.')
            else:
                yr,sc=st.selectbox('Ano e cenário da planilha',choices,format_func=lambda x:f'{x[0]} — {x[1]}',key='u_year'+token)
                targets=[r for r in traffic if r['secao'] in selected and (r['ano'],r['cenario'])==(yr,sc) and r['status']=='válido'];st.dataframe(targets,hide_index=True,use_container_width=True)
                if len(targets)!=len(selected):ready=False;st.warning('Alguma seção selecionada não possui tráfego válido para essa referência (ex.: S1\'). Desmarque-a; não haverá cópia automática.')
                mode=st.radio('Política temporal',['same','advance','scenario'],format_func=lambda k:{'same':'Exigir ano coincidente','advance':'Avançar ano-base (perfil único)','scenario':'Hipótese de cenário no ano original'}[k],key='u_mode'+token)
                mapping={};available=set();diag=[]
                try:
                    for sec in selected:
                        y,base,vals,_=base_profile(by[sec],data['TRAFFIC'],reconcile);available.update(r['VEH_ID'] for r in base)
                        diag.extend(dict(secao=sec,ano=y,VEH_ID=r['VEH_ID'],VEH_CAT=r['VEH_CAT'],AADT=r['AADT']) for r in base)
                except Exception as e:ready=False;st.warning(str(e))
                if diag:st.dataframe(diag,hide_index=True,use_container_width=True)
                if available:
                    st.caption('Confirme os IDs das quatro classes com a frota exportada do HDM-4. Nenhuma equivalência automática.')
                    for v in VEHICLES:mapping[v]=st.selectbox(v,[None]+sorted(available,key=str),key='u_veh'+token+v)
                mapped=st.checkbox('Conferi a correspondência VEH_ID ↔ classe e aprovo arredondar os volumes mantendo o total.',key='u_vehconfirm'+token)
                policy.update(ano=yr,cenario=sc,modo=mode,classes=mapping,reconciliacao=reconcile)
                if not mapped or None in mapping.values() or len(mapping)!=4:ready=False
                if ready:
                    try:edits+=exact_traffic_plan(data['SECTIONS'],data['TRAFFIC'],targets,mapping,mode,evidence,True,reconcile)
                    except Exception as e:ready=False;st.error(str(e))
        if edits:st.dataframe([e.asdict() for e in edits],hide_index=True,use_container_width=True)
        else:st.info('Nenhuma alteração efetiva aprovada.')
        plan=sha256(json_bytes([token,path,policy,[e.asdict() for e in edits],ready])).hexdigest()
        if st.button('Gerar pacote MDB auditado',key='u_generate'+token,disabled=not(ready and edits)):
            state['universal_pkg']=None
            try:
                with st.spinner('Gravando cópia e verificando registros...'):
                    pkg=generate_batch(ws,excel_bytes,[dict(path=path,road=paths[path],project='Estudo semântico',edits=edits,before=before,policy=policy)],[])
                state['universal_pkg']={'plan':plan,'data':pkg};st.success('Pacote verificado; reimporte em cópia de teste.')
            except Exception as e:st.error('Pacote cancelado: '+str(e))
        pkg=state['universal_pkg']
        if ready and pkg and pkg['plan']==plan:st.download_button('Baixar pacote MDB auditado',pkg['data'],file_name='HDM4_Estudo_Atualizado_v060.zip',mime='application/zip')
