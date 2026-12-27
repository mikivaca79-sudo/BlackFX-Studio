import math,tempfile,unittest
from pathlib import Path
from dataclasses import asdict
from engine import State, filters,response,headroom_db,preamp_db,render,load_settings,save_settings
from apo_backend import Backend,IntegrationError,FILE,BEGIN,END,HEADER
class DSPTests(unittest.TestCase):
    def test_flat(self):
        s=State.flat();self.assertEqual(response(s,[31,1000,16000]),[0,0,0])
        self.assertEqual(headroom_db(s),0)
    def test_bell(self):
        s=State.flat();s.gains[5]=6
        self.assertAlmostEqual(response(s,[1000])[0],6,places=8)
        self.assertAlmostEqual(headroom_db(s),6,places=7)
    def test_bypass_master(self):
        s=State.flat();s.gains[5]=12;s.preamp=6;s.bypass=True;s.master=50
        self.assertAlmostEqual(preamp_db(s),-6.020599913,places=7)
        b=render(s);self.assertNotIn(b"Filter:",b);self.assertNotIn(b"Copy:",b)
    def test_no_capture(self):
        b=render(State.flat())
        self.assertIn(b"Stage: post-mix",b);self.assertNotIn(b"Stage: capture",b)
    def test_advanced(self):
        s=State.flat();s.gains[2]=5;s.freqs[2]=340;s.qs[2]=2.5;s.width=125;s.balance=-40
        b=render(s);self.assertIn(b"Fc 340.000 Hz Gain 5.0000 dB Q 2.50000",b)
        self.assertIn(b"If: outputChannelCount == 2",b)
        self.assertIn(b"If: sampleRate > 680.000",b)
        self.assertIn(b"Copy: L=",b)
    def test_validation(self):
        s=State.from_dict(dict(gains=[float("nan")]*10,freqs=[float("inf")]*10,qs=[0]*10,master=200))
        self.assertEqual(s.gains,[0]*10);self.assertEqual(s.qs,[.2]*10);self.assertEqual(s.master,100)
        self.assertNotIn(b"nan",render(s));self.assertNotIn(b"inf",render(s))
    def test_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.json";s=State.flat();s.gains[2]=5;save_settings(s,{"demo":asdict(s)},False,p)
            state,presets,enabled,auto_start=load_settings(p)
            self.assertEqual(state.gains,s.gains);self.assertIn("demo",presets);self.assertFalse(enabled);self.assertFalse(auto_start)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.cfg=self.root/"config.txt";self.orig=b"# Curr config\r\nPreamp: -3 dB\r\n"
        self.cfg.write_bytes(self.orig);self.b=Backend(self.root,self.root/"backup")
    def tearDown(self):self.tmp.cleanup()
    def test_attach_preserve(self):
        self.assertTrue(self.b.attach());self.assertTrue(self.cfg.read_bytes().startswith(self.orig))
        self.assertEqual(self.b.mode(),"disabled");self.assertFalse(self.b.attach())
        self.assertEqual(len(list((self.root/"backup").iterdir())),1)
        self.assertEqual(next((self.root/"backup").iterdir()).read_bytes(),self.orig)
    def test_apply_and_disable(self):
        self.b.attach();s=State.flat();s.gains[5]=7
        self.b.apply(s);self.assertEqual(self.b.mode(),"enabled")
        self.assertIn(b"Gain 7.0000",self.b.target.read_bytes())
        self.b.apply(s,test=True);self.assertEqual(self.b.mode(),"test")
        self.b.disable();self.assertEqual(self.b.mode(),"disabled");self.assertNotIn(b"Filter:",self.b.target.read_bytes())
        self.assertTrue(self.cfg.read_bytes().startswith(self.orig))
    def test_detach_exact(self):
        self.b.attach();self.assertTrue(self.b.detach());self.assertEqual(self.cfg.read_bytes(),self.orig)
        self.assertFalse(self.b.status());self.assertFalse(self.b.detach())
    def test_refuse_colliding_file(self):
        self.b.target.write_bytes(b"Other app config")
        with self.assertRaises(IntegrationError):self.b.attach()
        self.assertEqual(self.cfg.read_bytes(),self.orig)
    def test_external_change(self):
        self.b.attach();data=self.cfg.read_bytes()+b"Preamp: -2 dB\r\n";self.cfg.write_bytes(data)
        with self.assertRaises(IntegrationError):self.b.apply(State.flat())
        self.assertEqual(self.cfg.read_bytes(),data)
        self.b.detach();self.assertEqual(self.cfg.read_bytes(),self.orig+b"Preamp: -2 dB\r\n")
    def test_malformed_block(self):
        self.cfg.write_bytes(self.orig+BEGIN+b"\n"+BEGIN+b"\n"+END)
        with self.assertRaises(IntegrationError):self.b.attach()
    def test_refuse_utf16(self):
        self.cfg.write_bytes("Preamp: 0 dB".encode("utf-16"))
        with self.assertRaises(IntegrationError):self.b.attach()
    def test_no_attach_no_write(self):
        with self.assertRaises(IntegrationError):self.b.apply(State.flat())
        self.assertFalse(self.b.target.exists())
    def test_user_edits_managed_block(self):
        self.b.attach();self.cfg.write_bytes(self.cfg.read_bytes().replace(b"Stage: post-mix",b"Stage: capture"))
        with self.assertRaises(IntegrationError):self.b.apply(State.flat())

class GUITest(unittest.TestCase):
    def test_real_tk(self):
        import tkinter as tk
        try:r=tk.Tk();r.destroy()
        except tk.TclError:self.skipTest("Sin pantalla")
        from main import App
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"config.txt").write_text("Preamp: -3 dB\n")
            b=Backend(p,p/"backup");b.attach()
            app=App(b,p/"settings.json")
            try:
                app.geometry("900x600");app.update()
                app.toggle();self.assertTrue(app.enabled);self.assertEqual(b.mode(),"enabled")
                app.band_vars[5].set(6);app.band_changed(5);app.flush()
                self.assertIn(b"Gain 6.0000",b.target.read_bytes())
                app.freq_edit.set("1300");app.q_edit.set("2");app.edit_band();app.flush()
                self.assertIn(b"Fc 1300.000",b.target.read_bytes())
                app.test_audio();self.assertEqual(b.mode(),"test")
                app.after_cancel(app.test_job);app.finish_test()
                self.assertEqual(b.mode(),"enabled")
                app.off();self.assertEqual(b.mode(),"disabled")
                app.close()
            finally:
                try:app.destroy()
                except tk.TclError:pass

if __name__=="__main__":unittest.main()
