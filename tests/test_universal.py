import unittest
from pathlib import Path
from hdm4_core.excel_reader import ExcelContent,read_excel
from hdm4_core.universal import *
from hdm4_core.logical_frames import detect,interpret
from test_traffic_update import fixture,applied
from hdm4_core.traffic_update import check_changes

ROAD492=Path('/mnt/data/Dados de projeto HDM - SC-492, S.M. Boa Vista - Romelandia.xlsx')
ORIG=Path('/mnt/data/files/Dados de projeto HDM - SC-110, Pomerode - Pé da Serra.xlsx')
QL=Path('/mnt/data/Quadros Lógicos - Individuais e Geral.xlsx')

def sample():
    return ExcelContent({ROAD:{'A8':'Segmentos','C8':'S1 - SC-492, A','E8':"S1' - SC-492, A",'A9':'Característica da rodovia','B9':'Unid.','C9':'Condições atuais','D9':'Condições futuras','E9':'Condições atuais','A12':'Extensão','B12':'km','C12':5.,'D12':5.,'E12':2.,'A15':'Panelas','B15':'n/km','C15':12.,'A16':'Área de bordo quebrada','B16':'m²/km','C16':20.,'A20':'Irregularidade (IRI)','B20':'mm/km','C20':4.,'D20':2.,'E20':12.,'A25':'Observação'},TRAFFIC:{'B11':'S1 - SC-492','C11':2024.,'D11':'2026 sem obra','E11':'2026 com obra',**{f'B{r}':v for r,v in enumerate((*VEHICLES,'Total'),12)},**{f'{c}{r}':v for c,vals in [('C',[60,10,20,10,100]),('D',[70,10,20,10,110]),('E',[50,10,15,5,80])] for r,v in enumerate(vals,12)}}},[],[])

class TestUniversal(unittest.TestCase):
    def test_shifted_headers_and_prime(self):
        d=interpret_study(sample());self.assertEqual([s['secao'] for s in d['sections']],['S1',"S1'"]);self.assertFalse(is_legacy_sc110(sample()));
        fields={r['codigo']:r for r in d['road'] if r['secao']=='S1' and r['cenario']=='ATUAL'};self.assertEqual(fields['LENGTH']['celula'],'C12');self.assertEqual(fields['PHOLE_NUM']['valor'],12);self.assertEqual(fields['EDGEBREAK']['valor'],20);self.assertEqual(fields['ROUGHNESS']['unidade'],'mm/km')
    def test_signed_deltas_and_missing(self):
        d=interpret_study(sample());delta=next(r for r in d['traffic'] if r['cenario']=='ATRAIDO_DESVIADO');self.assertEqual(delta['TOTAL'],-30);self.assertTrue(any("S1'" in x for x in d['warnings']));self.assertNotIn("S1'",{r['secao'] for r in d['traffic']})
    def test_invalid_total_and_missing(self):
        x=sample();x.sheets[TRAFFIC]['D16']=999.;del x.sheets[TRAFFIC]['E12'];d=interpret_study(x);self.assertEqual(len([r for r in d['traffic'] if r['status']=='inválido']),2);self.assertFalse(any(r['cenario']=='ATRAIDO_DESVIADO' for r in d['traffic']))
    def test_manual_only_and_unknown(self):
        x=ExcelContent({'Custom':{'D20':3.}},[],[]);self.assertFalse(interpret_study(x)['sections']);m=dict(aba='Custom',celula='D20',parametro='IRI',unidade='m/km',secao='S1',cenario='Atual');r=manual_records(x,[m])[0];self.assertEqual(r['valor'],3);self.assertEqual(r['autorizacao'],'somente leitura');self.assertRaises(ValueError,manual_records,x,[m,m])
    def test_exact_classes(self):
        s,t=fixture();d=interpret_study(sample());target=next(r for r in d['traffic'] if r['cenario']=='SEM_OBRA');m=dict(zip(VEHICLES,VEHICLES));ed=exact_traffic_plan(s,t,[target],m,'advance','origem',True,False);b={'SECTIONS':s,'TRAFFIC':t};a=applied(b,ed);check_changes(b,a,ed);self.assertEqual([r['AADT'] for r in a['TRAFFIC'] if r['SEC_ID']=='S1'],[70,10,20,10]);self.assertEqual(a['SECTIONS'][0]['MT_AADT'],110);self.assertEqual(a['SECTIONS'][0]['AADT_YEAR'],2026);self.assertEqual(a['SECTIONS'][0]['ROUGHNESS'],3.8);self.assertEqual(a['SECTIONS'][2],s[2])
    def test_block_scenarios_missing_and_year(self):
        s,t=fixture();d=interpret_study(sample());m=dict(zip(VEHICLES,VEHICLES));target=next(r for r in d['traffic'] if r['cenario']=='SEM_OBRA')
        for row in [dict(target,status='conflito resumo'),dict(target,cenario='COM_OBRA'),dict(target,cenario='ATRAIDO_DESVIADO')]:
            with self.assertRaises(ValueError):exact_traffic_plan(s,t,[row],m,'advance','origem',True,False)
        with self.assertRaises(ValueError):exact_traffic_plan(s,t,[target],m,'same','origem',True,False)
        with self.assertRaises(ValueError):exact_traffic_plan(s,t,[target],{v:'VL' for v in VEHICLES},'advance','origem',True,False)
    @unittest.skipUnless(ROAD492.exists(),'Arquivo operacional não distribuído')
    def test_real_sc492(self):
        d=interpret_study(read_excel(ROAD492.read_bytes()));self.assertEqual(len(d['sections']),9);self.assertEqual(len({r['rodovia'] for r in d['sections']}),3);self.assertEqual(len({r['secao'] for r in d['traffic']}),8);self.assertEqual(len(d['rates']),24);self.assertAlmostEqual(sum(r['valor'] for r in d['road'] if r['codigo']=='LENGTH' and r['cenario']=='ATUAL'),65.599);self.assertEqual(next(r for r in d['traffic'] if r['secao']=='S3' and r['ano']==2024)['status'],'conflito resumo');self.assertEqual(next(r for r in d['traffic'] if r['secao']=='S4' and r['cenario']=='ATRAIDO_DESVIADO')['TOTAL'],-708);self.assertEqual(len(d['formula_errors']),46)
    @unittest.skipUnless(ORIG.exists(),'Arquivo operacional não distribuído')
    def test_legacy_route(self):
        x=read_excel(ORIG.read_bytes());self.assertTrue(is_legacy_sc110(x));self.assertEqual(detect(x),'standard');self.assertEqual(len(interpret_study(x)['sections']),2)
    @unittest.skipUnless(QL.exists(),'Arquivo operacional não distribuído')
    def test_logical_route(self):
        x=read_excel(QL.read_bytes());self.assertEqual(detect(x),'logical');r,_=interpret(x);self.assertEqual(len(r),216)
