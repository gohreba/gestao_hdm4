"""Regressão: Exports na raiz e em pasta envolvente, sem selecionar projetos de restauração."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import unittest
from hdm4_core.workspace import inspect_zip, network_bytes
from hdm4_core.ql_mdb import matching_networks

JET = b'\x00\x01\x00\x00Standard Jet DB\x00' + b'\x00'*64


def fixture(prefix='', exports='Exports', extra=()):
    out=BytesIO()
    path=prefix+exports+'/SC-110, Pomerode - Pé da Serra.mdb'
    with ZipFile(out,'w') as z:
        z.writestr(prefix+'objects.dat',b'dat')
        z.writestr(prefix+'objects.idx',b'idx')
        z.writestr(path,JET)
        z.writestr(prefix+exports+'/Restauração SC-110, Pomerode.mdb',JET)
        z.writestr(prefix+exports+'/SC-283, Águas de Chapecó - Palmitos.mdb',JET)
        z.writestr(prefix+'NotExports/SC-110, outro.mdb',JET)
        for n in extra: z.writestr(n,JET)
    return out.getvalue(),path


class TestWorkspacePaths(unittest.TestCase):
    def test_root_exports(self):
        b,path=fixture()
        m=inspect_zip(b)
        self.assertEqual(m['network'],path)
        self.assertEqual(len(m['exports']),3)
        self.assertEqual(network_bytes(b,path),JET)
        self.assertEqual(matching_networks(b,'SC-110'),[path])

    def test_nested_exports(self):
        b,path=fixture('HDM4/')
        self.assertEqual(inspect_zip(b)['network'],path)

    def test_case_insensitive_exports(self):
        b,path=fixture(exports='EXPORTS')
        self.assertEqual(inspect_zip(b)['network'],path)

    def test_duplicate_sc110_rejected(self):
        b,_=fixture(extra=('Exports/SC-110, outra rede.mdb',))
        with self.assertRaisesRegex(ValueError,'2 rede SC-110'):
            inspect_zip(b)

    def test_missing_network_rejected(self):
        out=BytesIO()
        with ZipFile(out,'w') as z:
            z.writestr('objects.dat',b'dat'); z.writestr('objects.idx',b'idx')
            z.writestr('Exports/Restauração SC-110, Pomerode.mdb',JET)
            z.writestr('NotExports/SC-110, Pomerode.mdb',JET)
        with self.assertRaisesRegex(ValueError,'0 rede SC-110'):
            inspect_zip(out.getvalue())

    @unittest.skipUnless(Path('/mnt/data/HDM4_BNDES1.zip').is_file(),'workspace real não distribuído')
    def test_real_bndes1(self):
        b=Path('/mnt/data/HDM4_BNDES1.zip').read_bytes()
        m=inspect_zip(b)
        self.assertEqual(m['network'],'Exports/SC-110, Pomerode - Pé da Serra.mdb')
        self.assertEqual(len(m['exports']),20)
        self.assertEqual(len(network_bytes(b,m['network'])),262144)
        self.assertEqual(len(matching_networks(b,'SC-283')),1)
        self.assertEqual(len(matching_networks(b,'SC-110')),1)
