"""Regression based on read-only records of BNDES1; never writes operational MDBs."""
from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
import struct, unittest
from hdm4_core.traffic_update import base_profile, traffic_plan, proposal, check_changes
from test_traffic_update import applied


def fixture():
    sections=[{'ID':i,'SECT_ID':sid,'LENGTH':length,'MT_AADT':3000.,'AADT_YEAR':2020,'ROUGHNESS':3.2} for i,sid,length in [(1,"S1'",1.3),(2,'S1',2.4),(3,'S2',4.3),(4,'S3',5.53),(5,"S3'",6.37)]]
    traffic=[]
    for i in range(1,6):
        for v,x in enumerate([261,999,79,6102] if i<3 else [259,683,65,2470]):
            traffic.append(dict(SEC_ID=i,VEH_ID=v,VEH_CAT=0,YEAR_IDX=0,YEAR=2021,AADT=float(x)))
        for cat,year in [(2,2021),(3,2020)]:
            traffic.append(dict(SEC_ID=i,VEH_ID=0,VEH_CAT=cat,YEAR_IDX=0,YEAR=year,AADT=0.))
    return sections,traffic

class BndesLink(unittest.TestCase):
    def setUp(self): self.s,self.t=fixture()
    def test_numeric_not_label_or_position(self):
        y,rows,vals,_=base_profile(self.s[1],self.t,True)
        self.assertEqual(y,2021); self.assertEqual(sum(vals),7441); self.assertTrue(all(r['SEC_ID']==2 for r in rows))
        e,p=traffic_plan(self.s[::-1],self.t[::-1],{'S1':4950},ref_year=2026,year_mode='advance',source='test',confirmed=True,reconcile=True)
        self.assertEqual(sum(r['VMD novo'] for r in p),4950)
        self.assertTrue(all(x.key.get('SEC_ID',2)==2 for x in e)); self.assertTrue(all(x.key.get('VEH_CAT',0)==0 for x in e))
        before={'SECTIONS':self.s,'TRAFFIC':self.t}; check_changes(before,applied(before,e),e)
        self.assertTrue(any(x.field=='AADT_YEAR' and x.after==2026 for x in e))
    def test_block_without_reconciliation(self):
        with self.assertRaisesRegex(ValueError,'Reconciliação'): base_profile(self.s[1],self.t)
    def test_other_cat_nonzero_blocks(self):
        self.t[4]['AADT']=1
        with self.assertRaisesRegex(ValueError,'não nulo'): base_profile(self.s[0],self.t,True)
    def test_duplicate_id_blocks(self):
        self.s[1]['ID']=1
        with self.assertRaisesRegex(ValueError,'duplicado'): traffic_plan(self.s,self.t,{'S1':4950},ref_year=2026,year_mode='advance',source='test',confirmed=True,reconcile=True)
    def test_composition_only_preserves_actual_sum(self):
        e,p=traffic_plan(self.s,self.t,{'S1':None},heavy_classes={(1,0)},share=24.4,ref_year=2026,year_mode='scenario',source='test',confirmed=True,reconcile=True)
        self.assertEqual(sum(r['VMD novo'] for r in p),7441)
        self.assertTrue(any(x.field=='MT_AADT' and x.after==7441 for x in e));self.assertTrue(any(x.field=='AADT_YEAR' and x.after==2021 for x in e))
    def test_weighted_proposal_uses_real_profile(self):
        vals={r['SECT_ID']:sum(base_profile(r,self.t,True)[2]) for r in self.s}; out=proposal(self.s,list(vals),4950,vals)
        self.assertGreater(out['S1'],out['S2']);self.assertLess(abs(sum(out[r['SECT_ID']]*r['LENGTH'] for r in self.s)/sum(r['LENGTH'] for r in self.s)-4950),1)
    def test_actual_binary_read_only(self):
        path=Path('/mnt/data/HDM4_BNDES1.zip')
        if not path.exists(): self.skipTest('Operational archive not distributed')
        # Limited inspection of these exact Jet4 exports, not a generic MDB parser.
        with ZipFile(path) as z:
            for road,expected,target in [('SC-110',{'S1':1,'S2':2},5644),('SC-283',{"S1'":1,'S1':2,'S2':3,'S3':4,"S3'":5},4950)]:
                name=next(n for n in z.namelist() if n.startswith('Exports/'+road+',') and n.endswith('.mdb'))
                b=z.read(name)
                def rows(pg):
                    page=b[pg*4096:(pg+1)*4096]; end=4096
                    for j in range(struct.unpack_from('<H',page,12)[0]):
                        offset=struct.unpack_from('<H',page,14+2*j)[0]&0xfff;yield page[offset:end];end=offset
                sections=[];traffic=[]
                for r in rows(26):
                    off=struct.unpack_from('<11H',r,len(r)-38);sid=r[off[-1]:off[-2]].decode('utf-16le');i=struct.unpack_from('<I',r,346)[0]
                    sections.append(dict(ID=i,SECT_ID=sid,LENGTH=struct.unpack_from('<f',r,3)[0],MT_AADT=struct.unpack_from('<f',r,15)[0],AADT_YEAR=struct.unpack_from('<h',r,23)[0]))
                self.assertEqual({r['SECT_ID']:r['ID'] for r in sections},expected)
                for r in rows(30):
                    i,v,c,idx,year,aadt=struct.unpack_from('<Ihhhhf',r,2);traffic.append(dict(SEC_ID=i,VEH_ID=v,VEH_CAT=c,YEAR_IDX=idx,YEAR=year,AADT=aadt))
                totals={s['SECT_ID']:sum(base_profile(s,traffic,True)[2]) for s in sections}
                new=proposal(sections,list(totals),target,totals)
                edits,prev=traffic_plan(sections,traffic,new,ref_year=2026,year_mode='advance',source='test',confirmed=True,reconcile=True)
                self.assertTrue(edits);before={'SECTIONS':sections,'TRAFFIC':traffic};check_changes(before,applied(before,edits),edits)
