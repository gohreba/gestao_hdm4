"""Synthetic regression plus optional test with the user's operational workbook."""
from pathlib import Path
from io import BytesIO
import unittest, json
from collections import Counter
from hdm4_core.excel_reader import ExcelContent, read_excel
from hdm4_core.logical_frames import (detect, interpret, missing_reference_years, derive,
    consolidate, compare_general, edit_record, json_bytes, usable)
from hdm4_core.traffic_update import reference_options, reference
from hdm4_core.ql_export import xlsx_bytes

YEARS={'BASE':2023,'ATUAL':2026,'PROJETO':2026}

def fixture():
    sheets={}; pct=set()
    for sh,vol,speed,iri,length in [('101_SC-281_A-B',36500,40,4,10),('102_SC-281_C-D',109500,80,8,30)]:
        cells={'A1':'QUADRO LÓGICO SC-281 '+sh,'A2':'Rodovias','B2':'Lógica da Intervenção','C2':'Indicadores','D2':'Unidade','E2':'Fórmula','F2':'Situação BASE','G2':'Situação PROJETO','H2':'Situação Atual*','I2':'Fontes','J2':'Descrição do Indicador de Desempenho'}
        for row,label,unit,formula,base,project,current,desc in [
            (3,'Volume de tráfego','Veículos','Volume anual de veículos',vol,vol*2,vol*1.2,'BASE: Volume de veículos em 2023.\nPROJETO: após a conclusão em 2026.'),
            (4,'Velocidade média','km/h','HDM-4',speed,speed+5,'-',''),
            (5,'IRI','m/km','HDM-4',iri,3,'-',''),
            (6,'Arrecadação ISS','R$ x 1.000,00','ISS',100,200,150,''),
            (7,None,'%','',0,1,.5,'ATUAL: Variação na arrecadação de ISS até 30/09/2026.'),
            (8,'Emissão de CO2','Toneladas','HDM-4',10,8,'-',''),
            (9,'Reaproveitamento de Pneus Inservíveis (para obras com CAUQ Borracha)²','Toneladas','',0,5,2,''),
            (10,'Implantação e Pavimentação de Rodovias','km','',0,length,length,''),
            (11,'Restauração de Rodovias','km','','-','-','-','')]:
            for col,val in zip('CDEFGHIJ',(label,unit,formula,base,project,current,'SIE',desc)):
                if val is not None: cells[f'{col}{row}']=val
        cells.update({'A12':'Nota explicativa','C20':'Tabela auxiliar','D20':'km','F20':999})
        pct.update((sh,f'{c}7') for c in 'FGH'); sheets[sh]=cells
    return ExcelContent(sheets,[],[],pct)

class Bndes2(unittest.TestCase):
    def setUp(self): self.e=fixture(); self.rs,self.w=interpret(self.e,reference_years=YEARS)
    def test_detect_and_require_years(self):
        self.assertEqual(detect(self.e),'logical'); self.assertEqual(missing_reference_years(self.e),YEARS)
        with self.assertRaises(ValueError): interpret(self.e)
        with self.assertRaises(ValueError): interpret(self.e,reference_years={**YEARS,'ATUAL':2026.5})
    def test_block_and_identity(self):
        self.assertEqual(len(self.rs),54); self.assertEqual(len({r.sheet for r in self.rs}),2)
        self.assertNotIn('UNKNOWN',{r.code for r in self.rs}); self.assertFalse(any(r.cell.endswith('20') for r in self.rs))
    def test_merged_iss_and_footnote(self):
        r=next(r for r in self.rs if r.code=='ISS_CHANGE' and r.scenario=='ATUAL'); self.assertEqual(r.value,50); self.assertEqual(r.raw,.5)
        self.assertEqual(edit_record(r,-5,'Fonte').value,-5)
        self.assertIn('TIRES',{r.code for r in self.rs})
    def test_same_year_distinct_scenario(self):
        sh=self.rs[0].sheet; opts=reference_options(self.rs,sh)
        self.assertIn(('ATUAL',2026),opts); self.assertIn(('PROJETO',2026),opts)
        self.assertNotEqual(reference(self.rs,sh,2026,scenario='ATUAL')['AADT'].value,reference(self.rs,sh,2026,scenario='PROJETO')['AADT'].value)
    def test_weight_and_missing(self):
        c=consolidate(self.rs); find=lambda code,sc:next(r for r in c if r.code==code and r.scenario==sc)
        self.assertEqual(find('SPEED','BASE').value,70); self.assertEqual(find('IRI','BASE').value,7)
        self.assertIsNone(find('SPEED','ATUAL').value); self.assertEqual(find('ISS_CHANGE','ATUAL').value,50)
        self.assertIsNone(find('RESTORED_KM','PROJETO').value)
    def test_exports(self):
        from openpyxl import load_workbook
        self.assertIn('Base normalizada',load_workbook(BytesIO(xlsx_bytes(self.rs,self.rs,[]))).sheetnames)
        self.assertEqual(json.loads(json_bytes(self.rs,b'abc',[],{},YEARS))['reference_years'],YEARS)
    def test_year_conflict_requires_operator(self):
        s=next(iter(self.e.sheets.values())); s['J3']='BASE: Volume de veículos em 2022.\nPROJETO: após a conclusão em 2026.'
        self.assertIsNone(missing_reference_years(self.e)['BASE'])
    def test_actual_workbook(self):
        paths=list(Path('/mnt/data').glob('Quadros Lógicos - Individuais e Geral - BNDES 2.xlsx'))
        if not paths: self.skipTest('XLSX operacional não incluído no repositório.')
        e=read_excel(paths[0].read_bytes()); self.assertEqual(missing_reference_years(e),YEARS)
        r,w=interpret(e,reference_years=YEARS); self.assertEqual(len(r),336); self.assertEqual(len({x.sheet for x in r if not x.consolidated}),7)
        self.assertEqual(Counter(x.status for x in r),{'válido':258,'ausente':74,'unidade incompatível':2,'inválido':2})
        self.assertFalse(w); self.assertNotIn('UNKNOWN',{x.code for x in r})
        q=next(x for x in compare_general(r,consolidate(r)) if x['Indicador']=='Variação da arrecadação ISS' and x['Cenário']=='ATUAL')
        self.assertAlmostEqual(q['Original'],650.923939536,places=5); self.assertAlmostEqual(q['Recalculado'],4.80303128784,places=5)
        self.assertTrue(all(x.consolidated for x in r if x.sheet=='QL Geral'))
