"""Streamlit v0.5: select projects and independent parameters, then verify a batch."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from .logical_frames import usable
from .ql_mdb import matching_networks, project_networks
from .workspace import network_bytes
from .mdb_bridge import network_snapshot
from .traffic_update import section_rows,base_profile,proposal,traffic_plan,iri_edits,reference,reference_options,vehicle_key,num
from .network_package import generate_batch
from .ql_standard import overlay_iri
from .validation import PlannedChange


def render_network(st,stepdiag,step3,workspace_file,excel_bytes,records,days,projects):
    state=st.session_state
    if not workspace_file:
        with stepdiag: st.info('Carregue o workspace ZIP na aba 1.')
        with step3: st.info('O pacote MDB requer o workspace original.')
        return
    ws=workspace_file.getvalue(); year_token=json.dumps(state.get('ql_reference_years'),sort_keys=True).encode() if state.get('ql_reference_years') else b''; token=sha256(ws+excel_bytes+year_token).hexdigest()[:20]
    if state.get('net_token')!=token:
        state['net_token']=token; state['net_snapshots']={}; state['net_package']=None
    snapshots=state['net_snapshots']
    roads={p:next(r.road for r in records if r.sheet==p) for p in projects}
    with stepdiag:
        st.subheader('Inspeção das redes rodoviárias exportadas')
        available={}; titles={p:next(r.title for r in records if r.sheet==p) for p in projects}
        road_paths={}; inventory=[]
        for p,road in roads.items():
            try:
                if road not in road_paths: road_paths[road]=matching_networks(ws,road)
                candidates=road_paths[road]
                paths=project_networks(candidates,road,p,titles[p],list(roads.values()).count(road)>1)
                if paths: available[p]=paths
                inventory.append({'Projeto':p,'Rodovia':road,'Situação':'Candidato encontrado — inspecionar SECTIONS' if paths else ('Trecho não confirmado pelo nome do MDB' if candidates else 'Sem rede exportada correspondente'),'MDB(s) do trecho':' | '.join(paths) or '—'})
            except Exception as e:
                st.warning(f'{p}: {e}')
                inventory.append({'Projeto':p,'Rodovia':road,'Situação':'Falha na leitura do ZIP','MDB(s) do trecho':'—'})
        # Never offer one candidate as the network of two separate QL projects.
        duplicates={path for paths in available.values() for path in paths if sum(path in ps for ps in available.values())>1}
        if duplicates:
            for p in list(available):
                available[p]=[path for path in available[p] if path not in duplicates]
                if not available[p]: del available[p]
            for row in inventory:
                p=row['Projeto']
                if any(path in row['MDB(s) do trecho'].split(' | ') for path in duplicates):
                    row['MDB(s) do trecho']=' | '.join(available.get(p,[])) or '—'
                    row['Situação']='Ambiguidade de trecho — renomeie/reexporte a rede' if p not in available else 'Candidato não ambíguo — inspecionar SECTIONS'
        st.caption(f'{len(available)} de {len(projects)} projetos com candidato de rede em Exports. O vínculo ainda depende da inspeção e conferência das seções.')
        st.dataframe(inventory,hide_index=True,use_container_width=True)
        if len(available)<len(projects):
            st.warning('Para os projetos sem rede correspondente, exporte cada Road Network no HDM-4 para Exports com nome contendo rodovia e trecho. MDBs de Pavimentação/Restauração e RunData não substituem a rede.')
        if not available:
            st.warning('Nenhuma rede compatível encontrada em Exports.'); return
        chosen=st.multiselect('Projetos para inspecionar',list(available),key='net_projects_'+token)
        links={p:st.selectbox(f'MDB de rede · {p}',available[p],key='net_path_'+token+p) for p in chosen}
        if st.button('Inspecionar redes selecionadas (SECTIONS e TRAFFIC)',disabled=not chosen,key='net_inspect_'+token):
            state['net_package']=None
            for p,path in links.items():
                snapshots.pop(path,None)
                try:
                    with st.spinner('Inspecionando '+p),TemporaryDirectory() as tmp:
                        mdb=Path(tmp)/'network.mdb'; mdb.write_bytes(network_bytes(ws,path))
                        data=network_snapshot(mdb,('SECTIONS',),allow_download=True)
                        traffic_error=None
                        try: data.update(network_snapshot(mdb,('TRAFFIC',)))
                        except Exception as e: traffic_error=str(e)
                    snapshots[path]={'data':data,'traffic_error':traffic_error}
                except Exception as e: st.error(f'{p}: {e}')
        for p,path in links.items():
            snap=snapshots.get(path)
            if snap:
                with st.expander(f'{p} · {len(snap["data"]["SECTIONS"])} seções',expanded=True):
                    st.dataframe(snap['data']['SECTIONS'],hide_index=True,use_container_width=True)
                    if 'TRAFFIC' in snap['data']:
                        st.caption('TRAFFIC — composição e anos exportados'); st.dataframe(snap['data']['TRAFFIC'],hide_index=True,use_container_width=True)
                    else: st.warning('Tráfego não inspecionado; IRI continua disponível: '+str(snap['traffic_error']))
            else: st.info(f'{p}: inspecione a rede para liberar a conferência.')
    with step3:
        st.subheader('Pacote único de atualização seletiva — redes HDM-4')
        st.info('Escolha VMD, composição e/ou IRI independentemente. Parâmetros não selecionados são preservados, salvo os campos derivados indispensáveis para manter a coerência do tráfego. Nenhum valor ausente será inventado.')
        inspected={p:path for p,path in links.items() if path in snapshots}
        if not inspected:
            st.info('Na aba 4, selecione os projetos e clique em Inspecionar redes selecionadas.'); return
        batch=st.multiselect('Projetos a incluir no pacote',list(inspected),default=list(inspected),key='net_batch_'+token+sha256(str(list(inspected)).encode()).hexdigest()[:8])
        items=[]; all_valid=bool(batch)
        if len({inspected[p] for p in batch})!=len(batch):
            st.error('O mesmo MDB foi selecionado para mais de um projeto. Escolha redes distintas ou gere pacotes separados.'); return
        for p in batch:
            path=inspected[p]; key=token+sha256((p+'|'+path).encode()).hexdigest()[:12]; snap=snapshots[path]; data=snap['data']; road=roads[p]
            with st.expander(p,expanded=True):
                try:
                    by=section_rows(data['SECTIONS']); ids=list(by)
                    if not ids: raise ValueError('Rede sem seções.')
                except Exception as e: st.error(str(e)); all_valid=False; continue
                options=reference_options(records,p)
                if not options: st.warning('Nenhuma referência disponível.'); all_valid=False; continue
                scenario,year=st.selectbox('Referência do quadro lógico',options,format_func=lambda x:f'{x[0]} {x[1]}',key=key+'reference_v062')
                # Isolate all inputs and approvals by scenario AND year, never transfer a prior approval.
                key+=f'_{scenario}_{year}_'
                refs=reference(records,p,year,days,scenario=scenario); aad=refs.get('AADT'); hs=refs.get('HEAVY_SHARE'); iri=refs.get('IRI')
                if scenario=='PROJETO': st.warning('PROJETO / ALVO: valores previstos. A aplicação ao tráfego da rede constitui uma hipótese de simulação, não uma aferição nem uma atualização automática da alternativa de projeto. Utilize uma cópia de teste.')
                elif scenario=='BASE': st.info('BASE: referência histórica; não representa necessariamente a condição atual da rodovia.')
                a,b,c=st.columns(3); a.metric('VMD do quadro',f'{aad.value:,.0f}'.replace(',','.') if aad else 'Ausente'); b.metric('Carga do quadro',f'{hs.value:.2f}%' if hs else 'Ausente'); c.metric('IRI do quadro',f'{iri.value:.2f}' if iri else 'Ausente')
                for r in (aad,hs,iri):
                    if r: st.caption(f'{r.code} · {r.sheet}!{r.cell or "referência editada"} · {r.note} · Fonte: {r.source}')
                vmd=st.checkbox('Atualizar VMD total',key=key+'vmd',value=bool(aad and 'TRAFFIC' in data),disabled=not(aad and 'TRAFFIC' in data))
                comp=st.checkbox('Atualizar percentual de veículos de carga',key=key+'comp',value=False,disabled=not(hs and 'TRAFFIC' in data))
                do_iri=st.checkbox('Atualizar IRI por seção (somente aferido)',key=key+'iri',value=False)
                st.caption('Taxas de crescimento, tráfego gerado/atraído e demais dados dos cenários de projeto: preservados nesta versão.')
                if not(vmd or comp or do_iri): st.warning('Selecione pelo menos um parâmetro.'); all_valid=False; continue
                edits=[]; policy={'referencia':year,'referencia_cenario':scenario,'natureza_referencia':'projetada' if scenario=='PROJETO' else ('historica' if scenario=='BASE' else 'atual_informada'),'dias_por_ano':days,'vmd':vmd,'composicao':comp,'iri':do_iri}; before={'SECTIONS':data['SECTIONS']}; ready=True
                if vmd or comp:
                    before['TRAFFIC']=data['TRAFFIC']; st.caption('Selecione somente as seções que pertencem ao trecho de referência. As seções com apóstrofo podem representar segmentos adicionais: não presuma que fazem parte do projeto.')
                    st.dataframe([{k:r.get(k) for k in ('ID','SECT_ID','SECT_NAME','LENGTH','MT_AADT','AADT_YEAR','NM_AADT')} for r in data['SECTIONS']],hide_index=True,use_container_width=True)
                    selected=st.multiselect('Seções de tráfego a atualizar',ids,key=key+'secs')
                    if not selected: st.info('Selecione e confira as seções de tráfego.'); ready=False
                    else:
                        try:
                            numeric=all('ID' in by[s] for s in selected)
                            reconcile=False
                            if numeric:
                                st.caption('Vínculo numérico: SECTIONS.ID = TRAFFIC.SEC_ID. Categoria 0: perfil motorizado; categorias 2/3 só são excluídas quando todos os seus volumes são zero.')
                                diagnostics=[]
                                for sid in selected:
                                    rr=by[sid]; yy,bb,vv,_=base_profile(rr,data['TRAFFIC'],True)
                                    diagnostics.append({'Seção':sid,'ID':rr['ID'],'Ano SECTIONS':rr['AADT_YEAR'],'Ano TRAFFIC':yy,'VMD SECTIONS':rr['MT_AADT'],'VMD TRAFFIC (cat 0)':sum(vv)})
                                st.dataframe(diagnostics,hide_index=True,use_container_width=True)
                                mismatch=any(d['Ano SECTIONS']!=d['Ano TRAFFIC'] or abs(d['VMD SECTIONS']-d['VMD TRAFFIC (cat 0)'])>1 for d in diagnostics)
                                if mismatch:
                                    st.warning('O cadastro SECTIONS diverge do perfil TRAFFIC. Se aprovado, serão usados os volumes por classe como base; o total e o ano de SECTIONS serão reconciliados com a política temporal escolhida. Categorias adicionais de volume zero permanecem intactas.')
                                    reconcile=st.checkbox('Confirmo usar TRAFFIC (categoria 0) como referência original e reconciliar SECTIONS.MT_AADT/AADT_YEAR.',key=key+'reconcile'+sha256(json.dumps(diagnostics,default=str).encode()).hexdigest()[:12])
                                    if not reconcile: raise ValueError('Confirme a reconciliação acima somente após conferir os dados no HDM-4.')
                                policy['diagnostico_vinculo']=diagnostics; policy['reconciliar']=reconcile
                            profiles={s:base_profile(by[s],data['TRAFFIC'],reconcile) for s in selected}
                            length=sum(num(by[s]['LENGTH'],'LENGTH') for s in selected)
                            project_years=sorted({r.year for r in records if r.sheet==p and r.scenario=='PROJETO'})
                            length_year=year if scenario=='PROJETO' else (project_years[0] if len(project_years)==1 else None)
                            lengths=[r for r in records if r.sheet==p and r.scenario=='PROJETO' and r.year==length_year and r.code in ('RESTORED_KM','PAVED_KM') and usable(r)]
                            ql_length=sum(r.value for r in lengths)
                            st.caption(f'Extensão selecionada: {length:.3f} km; extensão de projeto no quadro: {ql_length:.3f} km' if ql_length else f'Extensão selecionada: {length:.3f} km')
                            if ql_length and abs(length-ql_length)>max(.05,.01*ql_length): st.warning('A extensão selecionada diverge da extensão do quadro. Confira se as seções adicionais realmente devem receber os valores; registre a justificativa.')
                            policy['secoes_trafego']=selected; policy['extensao_selecionada_km']=length; policy['extensao_ql_projeto_km']=ql_length
                            if vmd:
                                st.caption('Hipótese assistida: VMD agregado interpretado como média por extensão das seções selecionadas; preserva inicialmente a proporção relativa dos volumes originais. Confirme se essa metodologia é apropriada ao indicador.')
                                targets0=proposal(data['SECTIONS'],selected,aad.value,{s:sum(profiles[s][2]) for s in selected} if reconcile else None)
                                kid=sha256(json.dumps([selected,scenario,year,aad.value,targets0]).encode()).hexdigest()[:12]
                                targets={s:int(st.number_input(f'{s} · VMD proposto (veíc./dia)',min_value=1,max_value=2000000,value=targets0[s],step=1,key=key+kid+s)) for s in selected}
                                length=sum(num(by[s]['LENGTH'],'LENGTH') for s in selected)
                                avg=sum(targets[s]*by[s]['LENGTH'] for s in selected)/length
                                st.caption(f'Extensão selecionada: {length:.3f} km | média ponderada: {avg:.2f} | alvo: {aad.value:.2f} veíc./dia')
                                if abs(avg-aad.value)>1: raise ValueError('A média ponderada deve corresponder ao VMD do quadro (tolerância 1 veíc./dia).')
                            else:
                                targets={s:None for s in selected}; st.caption('Somente composição: o total original do perfil de cada seção será preservado; se aprovada a reconciliação, SECTIONS receberá esse total.')
                            classes=sorted({vehicle_key(r) for _,base,_,_ in profiles.values() for r in base},key=str)
                            heavy=None; share=None
                            if comp:
                                heavy=set(st.multiselect('Quais classes correspondem aos veículos de carga?',classes,format_func=lambda x:f'VEH_ID={x[0]} | VEH_CAT={x[1]}',key=key+'heavy'))
                                share=hs.value
                                st.warning('A participação de carga do quadro será aplicada a cada seção selecionada como hipótese, preservando as proporções internas de cada grupo. Ônibus não devem ser classificados como carga salvo definição expressa da fonte.')
                            modes={'same':'Exigir que o ano-base do MDB seja igual ao ano da referência','advance':'Alinhar o ano-base do MDB à referência (somente se cada seção tiver um único ano no perfil motorizado)','scenario':'Manter o ano original e usar os volumes como hipótese de cenário (não representa atualização cronológica)'}
                            mode=st.radio('Tratamento do ano-base do tráfego',list(modes),format_func=modes.get,key=key+'mode')
                            st.caption('Anos originais: '+', '.join(f'{s}: {profiles[s][0]}' for s in selected)+'. Anos e taxas dos MDBs de projeto não serão alterados; revise os vínculos no HDM-4.')
                            if any(len(profiles[s][3])>len(profiles[s][1]) for s in selected): st.warning('Há outros anos no perfil de tráfego. A atualização atua somente nas linhas do ano-base; séries posteriores são preservadas e devem ser conferidas.')
                            if mode!='same': st.warning('A política temporal pode afetar a projeção. Confira o ano de início e as alternativas do projeto antes de simular.')
                            ev=st.text_area('Justificativa e evidência do tráfego (fonte, data, hipóteses e representatividade)',key=key+'evtraf')
                            approval=sha256(json.dumps([scenario,year,selected,targets,sorted(heavy or [],key=str),share,mode,ev,days,reconcile],ensure_ascii=False).encode()).hexdigest()[:12]
                            project_ok=True
                            if scenario=='PROJETO':
                                project_ok=st.checkbox('Confirmo que utilizarei os valores PROJETO/ALVO como hipótese projetada de tráfego em uma cópia de simulação, não como dados aferidos.',key=key+'project_ok'+approval)
                            confirm=st.checkbox('Aprovo a correspondência das seções, a interpretação do VMD/carga e o tratamento temporal como entrada do modelo.',key=key+'oktraf'+approval)
                            policy.update({'ano_modo':mode,'targets':targets,'classes_carga':list(heavy or []),'percentual_carga':share,'fonte_trafego':ev,'hipotese_projetada_confirmada':scenario=='PROJETO' and project_ok,'referencias_ql':[r.asdict() for r in (aad if vmd else None,hs if comp else None) if r]})
                            origin=' | '.join([f'{r.sheet}!{r.cell} {r.scenario} {r.year}: {r.value}; {r.note}' for r in (aad if vmd else None,hs if comp else None) if r])+f' | política={mode}; reconciliar={reconcile} | {ev}'
                            if confirm and ev.strip() and project_ok:
                                plan,prev=traffic_plan(data['SECTIONS'],data['TRAFFIC'],targets,heavy,share,year,mode,origin,True,reconcile)
                                edits.extend(plan); st.dataframe(prev,hide_index=True,use_container_width=True)
                            else: st.info('Preencha a evidência e confirme a política de tráfego (e a hipótese projetada, quando aplicável) para gerar a prévia.'); ready=False
                        except Exception as e: st.warning(str(e)); ready=False
                if do_iri:
                    iri_choices=[r for r in records if r.sheet==p and r.code=='IRI' and r.scenario in ('BASE','ATUAL')]
                    iri_ref=st.selectbox('Referência da aferição de IRI',iri_choices,format_func=lambda r:f'{r.scenario} {r.year} · {r.value if usable(r) else "ausente"}',key=key+'iriref') if iri_choices else None
                    st.caption('O IRI agregado não será distribuído automaticamente. Informe os valores medidos por seção.')
                    iri_ids=st.multiselect('Seções de IRI a atualizar',ids,key=key+'irisecs')
                    values={s:st.number_input(f'{s} · IRI medido (m/km)',min_value=.2,max_value=20.,value=None,step=.1,key=key+'iri'+s+str(iri_ref.year if iri_ref else year)+(iri_ref.scenario if iri_ref else '')) for s in iri_ids}
                    ev=st.text_input('Evidência seccional do IRI (data, extensão, responsável)',key=key+'eviri')
                    approval_iri=sha256(json.dumps([values,ev,iri_ref.scenario if iri_ref else None,iri_ref.year if iri_ref else year],ensure_ascii=False).encode()).hexdigest()[:12]
                    conf=st.checkbox('Confirmo as aferições de IRI e sua aplicação à condição inicial.',key=key+'okiri'+approval_iri)
                    if conf and ev.strip() and iri_ids:
                        try:
                            ip=iri_edits(data['SECTIONS'],values,f'{p} {iri_ref.scenario if iri_ref else "ATUAL"} {iri_ref.year if iri_ref else year}; {ev}',True); edits.extend(ip); policy['iri_evidencia']=ev; policy['iri_referencia']=iri_ref.asdict() if iri_ref else None
                            if ip:
                                st.caption('Opcional: exportar planilha padrão com IRI aprovado.')
                                tmpl=st.file_uploader('Planilha padrão da mesma rodovia',type=['xlsx'],key=key+'template')
                                if tmpl:
                                    try:
                                        out=overlay_iri(tmpl.getvalue(),road,[PlannedChange(str(e.key['SECT_ID']),'ROUGHNESS','IRI',e.source,e.after,'m/km',.2,20) for e in ip]); st.download_button('Baixar planilha padrão IRI',out,file_name=f'{road}_Planilha_IRI.xlsx',key=key+'templateout')
                                    except Exception as e: st.error(str(e))
                        except Exception as e: st.warning(str(e)); ready=False
                    else: st.info('Selecione seções, preencha IRI e evidência e confirme.'); ready=False
                if edits:
                    st.write('Alterações físicas propostas'); st.dataframe([{'Tabela':e.table,'Chave':str(e.key),'Campo':e.field,'Antes':e.before,'Depois':e.after} for e in edits],hide_index=True,use_container_width=True)
                if not edits: st.warning('Nenhuma alteração efetiva aprovada neste projeto. Confira as confirmações e a prévia. Se todos os valores já coincidirem com o MDB, retire este projeto do pacote; não há alteração a gravar.'); ready=False
                if ready: items.append({'road':road,'project':p,'path':path,'before':before,'edits':edits,'policy':policy})
                all_valid=all_valid and ready
        st.divider(); st.caption('Todos os projetos selecionados precisam estar aprovados. A geração grava somente cópias temporárias e confere os valores após reabrir os MDBs. Os projetos de restauração e os objetos nativos permanecem intactos.')
        pid=sha256(json.dumps([token,[{**i,'edits':[e.asdict() for e in i['edits']]} for i in items],state.get('ql_events',[])],sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
        if st.button('Gerar pacote MDB auditado — todos os projetos selecionados',disabled=not all_valid,key='net_generate_'+token):
            state['net_package']=None
            try:
                with st.spinner('Gravando e reabrindo cópias dos MDBs…'):
                    content=generate_batch(ws,excel_bytes,items,state.get('ql_events',[]))
                state['net_package']={'id':pid,'data':content}; st.success('Todos os MDBs foram gravados em cópias e verificados. Pacote disponível.')
            except Exception as e: st.error('Pacote integralmente cancelado: '+str(e))
        pkg=state.get('net_package')
        if all_valid and pkg and pkg['id']==pid: st.download_button('Baixar pacote único para reimportação',pkg['data'],file_name='HDM4_Redes_Atualizadas_v064.zip',mime='application/zip',key='net_download_'+token)
