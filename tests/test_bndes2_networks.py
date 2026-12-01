"""Regressão de descoberta de redes BNDES2, sem escrita nos MDBs."""
import unittest
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from hdm4_core.ql_mdb import matching_networks, project_networks
from hdm4_core.excel_reader import read_excel
from hdm4_core.logical_frames import interpret

JET=b'\x00\x01\x00\x00Standard Jet DB\x00'+b'\x00'*64
A='Exports/BNDES 2023 - SC-281, Ituporanga - Atalanta.mdb'
B='Exports/BNDES 2023 - SC-283, Chapecó - Entr. Arvoredo.mdb'

def fixture():
    b=BytesIO()
    with ZipFile(b,'w') as z:
        for n in [A,B,'Exports/Pavimentação SC-281, Ituporanga - Atalanta.mdb','Exports/Restauração SC-283, Chapecó - Entr. Arvoredo.mdb','Exports/SC-2810, outro.mdb','Ex Ante/BNDES 2023 - SC-281, outro.mdb','Exports/Frota de Veículos - BNDES 2023.mdb']:
            z.writestr(n,JET)
        z.writestr('Exports/BNDES 2023 - SC-281, inválido.mdb',b'not a database')
    return b.getvalue()

class TestBndes2Networks(unittest.TestCase):
    def test_prefix_and_exclusions(self):
        b=fixture()
        self.assertEqual(matching_networks(b,'SC-281'),[A])
        self.assertEqual(matching_networks(b,'SC-283'),[B])
        self.assertEqual(matching_networks(b,'SC-156'),[])

    def test_shared_road_distinct_stretches(self):
        b=fixture(); paths=matching_networks(b,'SC-281')
        self.assertEqual(project_networks(paths,'SC-281','1198_SC-281_Ituporanga-Atalanta','QUADRO LÓGICO SC-281, trecho Ituporanga - Atalanta',True),[A])
        self.assertEqual(project_networks(paths,'SC-281','498_SC-281_S.P.Alc.-Angelina','QUADRO LÓGICO SC-281, trecho São Pedro de Alcântara - Angelina',True),[])
        self.assertEqual(project_networks(paths,'SC-281','498_SC-281_S.P.Alc.-Angelina','São Pedro de Alcântara - Angelina',False),[])

    def test_inverted_endpoint_and_accents(self):
        self.assertEqual(project_networks([B],'SC-283','227_SC-283_Arvoredo-Chapecó','Chapeco - Entr. Acesso para Arvoredo'),[B])

    def test_legacy_single_project(self):
        p='Exports/SC-110, Pomerode - Pé da Serra.mdb'
        self.assertEqual(project_networks([p],'SC-110','SC-110','Trecho'),[p])

    def test_real_bndes2_zip_and_workbook(self):
        z=Path('/mnt/data/BNDES2.zip'); x=Path('/mnt/data/Quadros Lógicos - Individuais e Geral - BNDES 2(1).xlsx')
        if not(z.is_file() and x.is_file()): self.skipTest('Arquivos operacionais não distribuídos.')
        records,_=interpret(read_excel(x.read_bytes()),reference_years={'BASE':2023,'PROJETO':2026,'ATUAL':2026})
        projects={r.sheet:r for r in records if not r.consolidated}; ws=z.read_bytes(); found={}
        for p,r in projects.items():
            paths=matching_networks(ws,r.road)
            found[p]=project_networks(paths,r.road,p,r.title,sum(x.road==r.road for x in projects.values())>1)
        self.assertEqual({p.split('_')[0]:v for p,v in found.items() if v},{'1198':[A],'227':[B]})
        self.assertEqual(len(projects),7)

if __name__=='__main__': unittest.main()
