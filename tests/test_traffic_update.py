from copy import deepcopy
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from unittest.mock import patch
import unittest,json
from hdm4_core.traffic_update import *
from hdm4_core.network_package import generate_batch
from hdm4_core.ql_mdb import matching_networks
from hdm4_core.logical_frames import interpret
from hdm4_core.excel_reader import read_excel


def fixture():
    sections=[]; traffic=[]
    for sid,l,total in [('S1',3,1000),('S2',7,2000),("S1'",1,1000)]:
        sections.append({'SECT_ID':sid,'LENGTH':l,'MT_AADT':total,'AADT_YEAR':2022,'ROUGHNESS':3.8,'NM_AADT':0,'OTHER':'keep'})
        for veh,cat,f in [('VL',1,.7),('ON',2,.1),('VC1',3,.15),('VC2',4,.05)]:
            traffic.append({'SEC_ID':sid,'VEH_ID':veh,'VEH_CAT':cat,'YEAR_IDX':0,'YEAR':2022,'AADT':total*f,'OTHER':'keep'})
    return sections,traffic


def applied(before,edits):
    after=deepcopy(before)
    for e in edits:
        r=next(r for r in after[e.table] if all(r[k]==v for k,v in e.key.items())); r[e.field]=e.after
    return after

class TrafficUpdate(unittest.TestCase):
    def setUp(self): self.s,self.t=fixture(); self.heavy={('VC1',3),('VC2',4)}
    def plan(self,targets,heavy=None,share=None,year=2022,mode='same'):
        return traffic_plan(self.s,self.t,targets,heavy,share,year,mode,'fonte',True)
    def test_vmd_only(self):
        e,p=self.plan({'S1':1500}); self.assertEqual(sum(r['VMD novo'] for r in p),1500); self.assertEqual([r['VMD novo'] for r in p],[1050,150,225,75]); self.assertFalse(any(x.field=='ROUGHNESS' for x in e)); self.assertFalse(any("S1'" in x.key.values() for x in e))
    def test_composition_only(self):
        e,p=self.plan({'S1':None},self.heavy,24.4); self.assertEqual(sum(r['VMD novo'] for r in p),1000); self.assertEqual(sum(r['VMD novo'] for r in p if r['Carga']),244); self.assertFalse(any(x.field=='MT_AADT' for x in e))
    def test_both(self):
        e,p=self.plan({'S1':4950},self.heavy,24.4); self.assertEqual(sum(r['VMD novo'] for r in p),4950); self.assertEqual(sum(r['VMD novo'] for r in p if r['Carga']),1208); self.assertTrue(any(x.field=='MT_AADT' for x in e))
    def test_proportional_weighted(self):
        x=proposal(self.s,['S1','S2'],5644); self.assertLessEqual(abs((x['S1']*3+x['S2']*7)/10-5644),1); self.assertNotIn("S1'",x)
    def test_rounding(self): self.assertEqual(allocate(5,[1,1,1]),[2,2,1]); self.assertEqual(allocate(0,[0,0]),[0,0])
    def test_year_block_and_modes(self):
        with self.assertRaisesRegex(ValueError,'difere'): self.plan({'S1':4950},year=2026)
        e,_=self.plan({'S1':4950},year=2026,mode='scenario'); self.assertFalse(any(x.field in ('YEAR','AADT_YEAR') for x in e))
        e,_=self.plan({'S1':4950},year=2026,mode='advance'); self.assertEqual(sum(x.field=='YEAR' for x in e),4); self.assertEqual(sum(x.field=='AADT_YEAR' for x in e),1)
    def test_multiple_years_block_advance(self):
        self.t.append({**self.t[0],'YEAR_IDX':1,'YEAR':2027})
        with self.assertRaisesRegex(ValueError,'múltiplos'): self.plan({'S1':4950},year=2026,mode='advance')
        e,_=self.plan({'S1':4950},year=2022); self.assertTrue(all(x.key.get('YEAR_IDX',0)==0 for x in e))
    def test_mismatch_and_duplicate_block(self):
        self.s[0]['MT_AADT']=10
        with self.assertRaisesRegex(ValueError,'difere'): self.plan({'S1':1500})
        self.s[0]['MT_AADT']=1000; self.t.append(self.t[0].copy())
        with self.assertRaisesRegex(ValueError,'duplicada'): self.plan({'S1':1500})
    def test_missing_class_block(self):
        with self.assertRaisesRegex(ValueError,'classifique'): self.plan({'S1':1500},set(),24.4)
    def test_confirmation_and_iri(self):
        with self.assertRaises(ValueError): traffic_plan(self.s,self.t,{'S1':1500},ref_year=2022)
        e=iri_edits(self.s,{'S2':2.7},'laudo',True); self.assertEqual(e[0].field,'ROUGHNESS'); self.assertEqual(e[0].after,2.7)
        with self.assertRaises(ValueError): iri_edits(self.s,{'S2':None},'laudo',True)
    def test_full_post_verification(self):
        e,_=self.plan({'S1':4950},self.heavy,24.4,2026,'advance'); before={'SECTIONS':self.s,'TRAFFIC':self.t}; a=applied(before,e); check_changes(before,a,e)
        a['SECTIONS'][1]['ROUGHNESS']=1.0
        with self.assertRaises(ValueError): check_changes(before,a,e)
    def test_batch_and_rollback(self):
        mem=BytesIO()
        paths=['Exports/SC-283, A.mdb','Exports/SC-110, B.mdb']
        with ZipFile(mem,'w') as z:
            for p in paths:z.writestr(p,b'Standard Jet DB fake')
            z.writestr('objects.dat',b'original')
        e,_=self.plan({'S1':1500}); before={'SECTIONS':self.s,'TRAFFIC':self.t}; items=[{'project':road,'road':road,'path':p,'edits':e,'before':before,'policy':{}} for road,p in zip(['SC-283','SC-110'],paths)]
        def mock(p,b,ed): p.write_bytes(p.read_bytes()+b' modified'); return {'ok':True,'alterados':len(ed)},applied(b,ed)
        with patch('hdm4_core.network_package.apply_network_and_verify',side_effect=mock):
            pack=generate_batch(mem.getvalue(),b'xl',items,[])
            with ZipFile(BytesIO(pack)) as z:
                self.assertEqual(len([n for n in z.namelist() if n.endswith('.mdb')]),2); self.assertNotIn('objects.dat',z.namelist()); self.assertEqual(len(json.loads(z.read('Auditoria/alteracoes.json'))['projetos']),2)
        calls=[]
        def fail_second(p,b,ed):
            calls.append(p)
            if len(calls)==2: raise ValueError('failure')
            return mock(p,b,ed)
        with patch('hdm4_core.network_package.apply_network_and_verify',side_effect=fail_second):
            with self.assertRaisesRegex(ValueError,'failure'): generate_batch(mem.getvalue(),b'xl',items,[])
        self.assertEqual(len(calls),2)
    def test_real_inputs(self):
        xl=Path('/mnt/data/Quadros Lógicos - Individuais e Geral(1).xlsx'); ws=Path('/mnt/data/HDM4_BNDES1.zip')
        if not xl.exists() or not ws.exists():self.skipTest('Arquivos operacionais não distribuídos.')
        rs,_=interpret(read_excel(xl.read_bytes()))
        for road,vmd,share in [('SC-110',5644,18.6),('SC-283',4950,24.4)]:
            project=next(r.sheet for r in rs if r.road==road); ref=reference(rs,project,2026); self.assertEqual(ref['AADT'].value,vmd);self.assertAlmostEqual(ref['HEAVY_SHARE'].value,share);self.assertNotIn('IRI',ref);self.assertEqual(len(matching_networks(ws.read_bytes(),road)),1)
