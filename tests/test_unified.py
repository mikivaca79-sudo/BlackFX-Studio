import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from apo_backend import Backend,is_factory_example
from integration import command
from windows_endpoint import Output, output

class UnifiedTests(unittest.TestCase):
    def test_fresh_factory_profile_neutralized_with_backup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); cfg=p/"config.txt"
            orig=b"Preamp: -6 dB\r\nInclude: example.txt\r\nGraphicEQ: 25 0; 100 0; 1000 0\r\n"
            cfg.write_bytes(orig); b=Backend(p,p/"backups")
            self.assertTrue(b.attach(fresh=True))
            self.assertNotIn(b"Preamp: -6",cfg.read_bytes())
            self.assertEqual(next((p/"backups").iterdir()).read_bytes(),orig)
            self.assertEqual(b.mode(),"disabled")
    def test_preexisting_factory_profile_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); orig=b"Preamp: -6 dB\nInclude: example.txt\n"; (p/"config.txt").write_bytes(orig)
            b=Backend(p,p/"backup"); b.attach()
            self.assertTrue(b.config.read_bytes().startswith(orig))
            b.detach();self.assertEqual(b.config.read_bytes(),orig)
    def test_fresh_unknown_filters_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); orig=b"Preamp: -4 dB\nInclude: custom.txt\n";(p/"config.txt").write_bytes(orig)
            b=Backend(p,p/"backup"); b.attach(fresh=True)
            self.assertTrue(b.config.read_bytes().startswith(orig))
    def test_example_recognition(self):
        self.assertTrue(is_factory_example(b"Preamp: -6 dB\nInclude: example.txt\n"))
        self.assertFalse(is_factory_example(b"Preamp: -6 dB\nInclude: example.txt\nGraphicEQ: 25 3\n"))
        self.assertFalse(is_factory_example(b"Preamp: -6 dB\nInclude: example.txt\nFilter: ON PK Fc 100 Hz Gain 1 dB Q 1\n"))
        self.assertFalse(is_factory_example(b"\xff\0"))
    def test_installer_idempotent_then_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); orig=b"Preamp: -2 dB\n";(p/"config.txt").write_bytes(orig)
            with patch("apo_backend.HOME",p):
                self.assertEqual(command("integrate",p),0)
                self.assertEqual(command("integrate",p),0)
                self.assertEqual(Backend(p).mode(),"disabled")
                self.assertEqual(command("detach",p),0)
                self.assertEqual(command("detach",p),0)
            self.assertEqual((p/"config.txt").read_bytes(),orig)
    def test_motor_missing(self):
        with patch("integration.locate",return_value=None):
            self.assertEqual(command("integrate"),2)
            self.assertEqual(command("detach"),0)
    def test_protect_invalid_config(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/"config.txt"; f.write_bytes(b"# BEGIN BLACKFX DIRECT 4.0\n")
            with self.assertLogs(level="ERROR"):
                self.assertEqual(command("integrate",p),1)
            self.assertEqual(f.read_bytes(),b"# BEGIN BLACKFX DIRECT 4.0\n")
    def test_endpoint(self):
        self.assertTrue(Output("CABLE Input (VB-Audio Virtual Cable)").likely_virtual)
        self.assertFalse(Output("Altavoces (High Definition Audio Device)").likely_virtual)
        info=output()
        self.assertIsInstance(info,Output)
        self.assertTrue(info.name)

if __name__=="__main__":unittest.main()
