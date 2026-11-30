"""Regression of the target selector, proposal approval and audit in tab 5."""
import unittest
from contextlib import nullcontext
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile
from hdm4_core.logical_frames import interpret
from hdm4_core.traffic_update import reference, reference_options
from hdm4_core.network_ui import render_network
from test_ql_target_reference import screenshot_fixture
from test_traffic_update import fixture


class FakeStreamlit:
    """Small test double for the actual render_network control flow (not browser)."""
    def __init__(self, state, chosen_reference, projected_ok=True, approved=True):
        self.session_state=state; self.chosen_reference=chosen_reference
        self.projected_ok=projected_ok; self.approved=approved
        self.generate_disabled=None; self.ref_options=None; self.metrics={}; self.warnings=[]; self.keys=[]
    def selectbox(self,label,options,**kw):
        self.keys.append(kw.get('key'))
        if label=='Referência do quadro lógico':
            self.ref_options=options
            assert self.chosen_reference in options
            return self.chosen_reference
        return options[0]
    def multiselect(self,label,options,**kw):
        if label=='Seções de tráfego a atualizar': return ['S1','S2']
        return list(options)
    def button(self,label,**kw):
        if label.startswith('Gerar pacote'):
            self.generate_disabled=kw['disabled']; return not kw['disabled']
        return False
    def checkbox(self,label,**kw):
        self.keys.append(kw.get('key'))
        if kw.get('disabled'): return False
        if label.startswith('Confirmo que utilizarei'): return self.projected_ok
        if label.startswith('Aprovo'): return self.approved
        return kw.get('value',False)
    def number_input(self,label,**kw): return kw['value']
    def radio(self,label,options,**kw): return 'advance'
    def text_area(self,*a,**kw): return 'Quadro lógico, hipótese para simulação em cópia.'
    def expander(self,*a,**kw): return nullcontext()
    def spinner(self,*a,**kw): return nullcontext()
    def columns(self,n): return [self]*n
    def metric(self,label,value): self.metrics[label]=value
    def warning(self,m): self.warnings.append(m)
    def __getattr__(self,name): return lambda *a,**kw: None


class NetworkReference(unittest.TestCase):
    def setUp(self):
        self.records,_=interpret(screenshot_fixture()); self.project=self.records[0].sheet
    def test_options_and_exact_scenario(self):
        self.assertEqual(reference_options(self.records,self.project),[('ATUAL',2021),('PROJETO',2024)])
        self.assertEqual(reference(self.records,self.project,2021)['AADT'].value,4326)
        self.assertEqual(reference(self.records,self.project,2024,scenario='PROJETO')['AADT'].value,6047)
        self.assertEqual(reference(self.records,self.project,2024),{})
        self.assertNotIn('HEAVY_SHARE',reference(self.records,self.project,2024,scenario='PROJETO'))
        self.assertNotIn('IRI',reference(self.records,self.project,2024,scenario='PROJETO'))
    def test_same_year_and_base_do_not_mix(self):
        r=next(r for r in self.records if r.code=='ANNUAL_TRAFFIC' and r.scenario=='ATUAL')
        rs=self.records+[replace(r,year=2024,scenario='ATUAL'),replace(r,year=2024,scenario='BASE')]
        self.assertEqual(reference_options(rs,self.project),[('ATUAL',2024),('ATUAL',2021),('PROJETO',2024),('BASE',2024)])
        self.assertEqual(reference(rs,self.project,2024,scenario='BASE')['AADT'].value,4326)
        self.assertEqual(reference(rs,self.project,2024,scenario='PROJETO')['AADT'].value,6047)
        self.assertEqual(reference(rs,self.project,2024,scenario='ATUAL')['AADT'].value,4326)
    def render(self,ref,projected_ok=True,approved=True):
        path='Exports/SC-110, Pomerode - Pe da Serra.mdb'; w=BytesIO()
        with ZipFile(w,'w') as z: z.writestr(path,b'Standard Jet DB fake')
        excel=b'fixture'; token=sha256(w.getvalue()+excel).hexdigest()[:20]
        s,t=fixture(); state={'net_token':token,'net_snapshots':{path:{'data':{'SECTIONS':s,'TRAFFIC':t},'traffic_error':None}}}
        st=FakeStreamlit(state,ref,projected_ok,approved)
        with patch('hdm4_core.network_ui.matching_networks',return_value=[path]),patch('hdm4_core.network_ui.generate_batch',return_value=b'test') as gen:
            render_network(st,nullcontext(),nullcontext(),w,excel,self.records,365,[self.project]); args=gen.call_args
        return st,args
    def test_project_selection_generates_plan_and_preserves_iri(self):
        st,args=self.render(('PROJETO',2024))
        self.assertIn(('PROJETO',2024),st.ref_options); self.assertEqual(st.metrics['VMD do quadro'],'6.047'); self.assertFalse(st.generate_disabled,st.warnings)
        item=args.args[2][0]; policy=item['policy']; self.assertEqual(policy['referencia'],2024); self.assertEqual(policy['referencia_cenario'],'PROJETO'); self.assertTrue(policy['hipotese_projetada_confirmada'])
        self.assertEqual(policy['referencias_ql'][0]['cell'],'G4'); self.assertEqual(policy['referencias_ql'][0]['scenario'],'PROJETO')
        self.assertTrue(any(e.field=='AADT' for e in item['edits'])); self.assertFalse(any(e.field=='ROUGHNESS' for e in item['edits'])); self.assertTrue(all('PROJETO 2024' in e.source for e in item['edits']))
    def test_project_requires_explicit_confirmation(self):
        st,args=self.render(('PROJETO',2024),projected_ok=False); self.assertTrue(st.generate_disabled); self.assertIsNone(args)
    def test_actual_remains_available_and_approval_keys_differ(self):
        actual,args=self.render(('ATUAL',2021)); projected,_=self.render(('PROJETO',2024)); self.assertFalse(actual.generate_disabled,actual.warnings); self.assertEqual(actual.metrics['VMD do quadro'],'4.326'); self.assertEqual(args.args[2][0]['policy']['referencia_cenario'],'ATUAL')
        self.assertFalse(set(k for k in actual.keys if 'oktraf' in k)&set(k for k in projected.keys if 'oktraf' in k))
    def test_regular_approval_still_required(self):
        st,args=self.render(('PROJETO',2024),approved=False); self.assertTrue(st.generate_disabled); self.assertIsNone(args)
