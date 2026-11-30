"""Regressão da estrutura Situação Atual / Situação Alvo (captura de tela)."""
import unittest
from io import BytesIO
from openpyxl import Workbook
from hdm4_core.excel_reader import read_excel
from hdm4_core.logical_frames import header, detect, interpret, derive, consolidate, usable
from hdm4_core.ql_export import xlsx_bytes
from openpyxl import load_workbook


def screenshot_fixture():
    w=Workbook(); s=w.active; s.title='SC-110, Pomerode - Pé da Serra'
    s.append(['RODOVIAS','Lógica da Intervenção','Indicadores','Unidade','Fórmula','Situação Atual (2021)','Situação Alvo (2024)','Fontes','Descrição do Indicador de Desempenho'])
    s.append(['Alvo Estratégico','','Empregos Diretos gerados pelo projeto','Empregos','',0,100,'SIE',''])
    s.append(['','','Número de pessoas beneficiadas','Pessoas','',0,219140,'IBGE',''])
    s.append(['Objetivo','','Volume de tráfego','Veículos','Volume anual de veículos da rodovia.',1578990,2207155,'SIE','Volume estimado'])
    s.append(['','','Nível de Serviço','Classe','', 'B','B','SIE',''])
    s.append(['','','Índice de Irregularidade longitudinal - IRI','m/km','HDM-4','-','-','SIE',''])
    s.append(['','','Custos de Transporte nos trechos de rodovias contemplados na Operação','R$/veic.km','','-','-','SIE',''])
    s.append(['','','Velocidade média','Km/h','','-','-','SIE',''])
    s.append(['','','Tempo de viagem','Minutos','','-','-','SIE',''])
    s.append(['','','Custo de manutenção (conjunto para implantação e rodovia restauração)','R$/km','','-','-','SIE',''])
    s.append(['','','Implantação e Pavimentação de Rodovias','km','',0,0,'SIE',''])
    s.append(['','','Restauração de rodovias','km','',0,11.04,'SIE',''])
    b=BytesIO(); w.save(b); return read_excel(b.getvalue())


class TargetReference(unittest.TestCase):
    def test_header_actual_target(self):
        h,refs=header({'F':'Situação Atual (2021)','G':'Situação Alvo (2024)'})
        self.assertEqual(refs,{'F':('ATUAL',2021),'G':('PROJETO',2024)})
    def test_legacy_references(self):
        self.assertEqual(header({'F':'Situação BASE - 2022','G':'Situação PROJETO - 2024','H':'Situação Atual - 2026'})[1],{'F':('BASE',2022),'G':('PROJETO',2024),'H':('ATUAL',2026)})
    def test_alias_duplicates(self):
        with self.assertRaises(ValueError): header({'F':'Situação Alvo (2024)','G':'Situação Projeto (2024)'})
        self.assertEqual(header({'F':'Situação Alvo / Projeto (2024)'})[1],{'F':('PROJETO',2024)})
    def test_ambiguous_header_is_warned(self):
        e=screenshot_fixture(); s=next(iter(e.sheets.values())); s['G1']='Situação Atual / Alvo (2024)'
        rs,w=interpret(e); self.assertTrue(any('G1' in x for x in w)); self.assertEqual({r.year for r in rs},{2021})
    def test_read_both_columns(self):
        e=screenshot_fixture(); self.assertEqual(detect(e),'logical'); rs,w=interpret(e); self.assertEqual(len(rs),22); self.assertEqual(w,[])
        self.assertEqual({(r.scenario,r.year) for r in rs},{('ATUAL',2021),('PROJETO',2024)})
        traffic={r.year:(r.value,r.cell) for r in rs if r.code=='ANNUAL_TRAFFIC'}
        self.assertEqual(traffic,{2021:(1578990,'F4'),2024:(2207155,'G4')})
        self.assertEqual({r.year:r.value for r in derive(rs,365)},{2021:4326,2024:6047})
        self.assertTrue(all(not usable(r) for r in rs if r.code=='IRI'))
        self.assertEqual(next(r.value for r in rs if r.code=='RESTORED_KM' and r.scenario=='PROJETO'),11.04)
    def test_consolidation_and_export(self):
        rs,_=interpret(screenshot_fixture()); c=consolidate(rs)
        self.assertEqual(next(r.value for r in c if r.code=='RESTORED_KM' and r.year==2024),11.04)
        w=load_workbook(BytesIO(xlsx_bytes(rs,rs,[])),data_only=True)
        values=[str(v) for row in w['Quadros individuais'].values for v in row if v is not None]
        self.assertIn('PROJETO 2024',values); self.assertIn('ATUAL 2021',values)
