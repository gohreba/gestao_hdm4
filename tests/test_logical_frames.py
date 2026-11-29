from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import unittest
from hdm4_core.logical_frames import *
from hdm4_core.excel_reader import ExcelContent
from hdm4_core.ql_mdb import iri_plan, matching_networks, ql_package
from hdm4_core.ql_export import xlsx_bytes
from hdm4_core.ql_standard import overlay_iri


def synthetic():
    sheets={}
    for road,length,iri,traffic in [('SC-110',10,3,36500),('SC-283',30,7,73000)]:
        s={'B2':f'QUADRO LÓGICO {road}','D6':'Indicadores','E6':'Unidade','F6':'Fórmula','H6':'Situação BASE - 2022','I6':'Situação PROJETO - 2024','K6':'Situação Atual - 2026','L6':'Fontes','M6':'Descrição do Indicador de Desempenho'}
        for i,(label,unit,f,base,project,current) in enumerate([('Volume de tráfego','Veículos','Volume anual',traffic,traffic*2,traffic),('IRI','m/km','HDM',iri,2,'-'),('Implantação e Pavimentação de Rodovias','km','',0,length,0),('Restauração de Rodovias','km','',0,0,0),('Percentual de veículos de carga','%','',20,30,21),('Nível de serviço','Classe','', 'B','A','-'),('Empregos diretos','Empregos','',0,10,8)],7):
            s.update({f'D{i}':label,f'E{i}':unit,f'F{i}':f,f'H{i}':base,f'I{i}':project,f'K{i}':current,f'L{i}':'SIE',f'M{i}':'ATUAL: Sistema Rodoviário Estadual 2022' if i==11 else ''})
        sheets[road]=s
    return ExcelContent(sheets,[],[])

class LogicalFrames(unittest.TestCase):
    def setUp(self): self.e=synthetic(); self.rs,self.w=interpret(self.e)
    def test_shifted_header(self): self.assertEqual(detect(self.e),'logical'); self.assertEqual(len(self.rs),42)
    def test_derived_and_zero(self):
        self.assertEqual(next(r.value for r in derive(self.rs) if r.road=='SC-110' and r.scenario=='ATUAL'),100)
        self.assertTrue(usable(next(r for r in self.rs if r.code=='PAVED_KM' and r.scenario=='BASE')))
    def test_aggregate(self):
        c=consolidate(self.rs); self.assertEqual(next(r.value for r in c if r.code=='IRI' and r.scenario=='BASE'),6)
        self.assertIsNone(next(r.value for r in c if r.code=='IRI' and r.scenario=='ATUAL'))
        self.assertIsNone(next(r.value for r in c if r.code=='LOS' and r.scenario=='BASE'))
    def test_unrecognized_and_override(self):
        self.e.sheets['SC-110']['D8']='Medida longitudinal'; a,_=interpret(self.e); self.assertIn('UNKNOWN',{r.code for r in a}); a,_=interpret(self.e,{'medida longitudinal':'IRI'}); self.assertNotIn('UNKNOWN',{r.code for r in a})
    def test_bad_unit_and_formula(self):
        self.e.sheets['SC-110']['E8']='km'; self.e.formula_errors=[{'aba':'SC-110','celula':'H7'}]; a,_=interpret(self.e)
        self.assertEqual(next(r.status for r in a if r.sheet=='SC-110' and r.cell=='H8'),'unidade incompatível'); self.assertEqual(next(r.status for r in a if r.sheet=='SC-110' and r.cell=='H7'),'erro de fórmula')
    def test_missing_current_and_edit(self):
        r=next(r for r in self.rs if r.code=='IRI' and r.scenario=='ATUAL'); self.assertFalse(usable(r)); self.assertEqual(edit_record(r,3.5,'Laudo').value,3.5)
        with self.assertRaises(ValueError): edit_record(r,3.5,'')
        with self.assertRaises(ValueError): edit_record(r,21,'Laudo')
    def test_new_reference(self):
        rs=add_reference(self.rs,2027); new=[r for r in rs if r.year==2027]; self.assertEqual(len(new),14); self.assertTrue(all(r.value is None for r in new))
        with self.assertRaises(ValueError): add_reference(rs,2027)
    def test_excel_percentage_style(self):
        self.e.sheets['SC-110']['K11']=.186
        self.e.percent_cells.add(('SC-110','K11'))
        a,_=interpret(self.e)
        self.assertAlmostEqual(next(r.value for r in a if r.sheet=='SC-110' and r.cell=='K11'),18.6)
    def test_temporal_warning(self): self.assertTrue(any('2022' in r.note for r in self.rs if r.code=='HEAVY_SHARE' and r.scenario=='ATUAL'))
    def test_iri_plan(self):
        r=next(r for r in self.rs if r.code=='IRI' and r.scenario=='ATUAL'); rows=[{'SECT_ID':'S1','ROUGHNESS':3.6},{'SECT_ID':'S2','ROUGHNESS':4.1}]
        c=iri_plan(r,rows,{'S1':3.5},True,'Laudo por seção'); self.assertEqual((c[0].antes,c[0].valor,c[0].campo),(3.6,3.5,'ROUGHNESS'))
        with self.assertRaises(ValueError): iri_plan(r,rows,{'S1':3.5},False,'Laudo')
        with self.assertRaises(ValueError): iri_plan(r,rows,{'S3':3.5},True,'Laudo')
        p=next(r for r in self.rs if r.code=='IRI' and r.scenario=='PROJETO')
        with self.assertRaises(ValueError): iri_plan(p,rows,{'S1':3.5},True,'Laudo')
        with self.assertRaises(ValueError): iri_plan(r,rows+rows,{'S1':3.5},True,'Laudo')
    def test_mdb_match_and_package(self):
        mem=BytesIO()
        with ZipFile(mem,'w') as z:
            z.writestr('HDM4/Exports/SC-110, Trecho.mdb',b'\x00\x01\x00\x00Standard Jet DB'+b'x'); z.writestr('HDM4/Exports/SC-1100.mdb',b'Standard Jet DB')
        self.assertEqual(matching_networks(mem.getvalue(),'SC-110'),['HDM4/Exports/SC-110, Trecho.mdb'])
        r=next(r for r in self.rs if r.code=='IRI' and r.scenario=='ATUAL'); c=iri_plan(r,[{'SECT_ID':'S1','ROUGHNESS':3.6}],{'S1':3.5},True,'Laudo')
        with self.assertRaises(ValueError): ql_package(b'a',b'a','x.mdb',b'xl',c,{'ok':True,'alterados':1},r,[])
        p=ql_package(b'a',b'b','x.mdb',b'xl',c,{'ok':True,'alterados':1},r,[])
        with ZipFile(BytesIO(p)) as z: self.assertIn('Auditoria/alteracoes.json',z.namelist()); self.assertNotIn('objects.dat',z.namelist())
    def test_xlsx_export(self):
        from openpyxl import load_workbook
        w=load_workbook(BytesIO(xlsx_bytes(self.rs,self.rs,[])),data_only=True); self.assertIn('QL Geral recalculado',w.sheetnames); self.assertIn('Base normalizada',w.sheetnames)

class RealFiles(unittest.TestCase):
    def test_real_quadros(self):
        p=Path('/mnt/data/Quadros Lógicos - Individuais e Geral.xlsx')
        if not p.exists(): self.skipTest('Arquivo operacional não publicado.')
        e=read_excel(p.read_bytes()); rs,w=interpret(e); self.assertEqual(len(rs),216); self.assertEqual(len(w),0); self.assertNotIn('UNKNOWN',{r.code for r in rs}); self.assertFalse(any(r['Status']=='Divergência' for r in compare_general(rs,consolidate(rs))))
        self.assertEqual(next(r.value for r in derive(rs) if r.road=='SC-110' and r.scenario=='ATUAL'),5644)
        self.assertEqual(next(r.value for r in derive(rs) if r.road=='SC-283' and r.scenario=='PROJETO'),4783)
        self.assertIsNone(next(r.value for r in rs if r.road=='SC-110' and r.code=='IRI' and r.scenario=='ATUAL'))
    def test_real_template_overlay(self):
        p=Path('/mnt/data/Dados de projeto HDM - SC-110, Pomerode - Pé da Serra.xlsx')
        if not p.exists(): self.skipTest('Modelo operacional não publicado.')
        e=read_excel(p.read_bytes()); self.assertEqual(detect(e),'standard'); r=next(r for r in interpret(synthetic())[0] if r.code=='IRI' and r.scenario=='ATUAL'); plan=iri_plan(r,[{'SECT_ID':'S1','ROUGHNESS':3.6}],{'S1':3.5},True,'Laudo')
        new=read_excel(overlay_iri(p.read_bytes(),'SC-110',plan)); self.assertEqual(new.cell('Características das rodovias','C30'),3.5)
        self.assertEqual(new.cell('Características das rodovias','H30'),e.cell('Características das rodovias','H30'))
        with self.assertRaises(ValueError): overlay_iri(p.read_bytes(),'SC-283',plan)
