import math, os, tempfile, threading, unittest, wave, struct
from pathlib import Path
from dataclasses import asdict
from native_api import Native,Engine,Audio,NativeError
from wave_io import inspect,blocks,decode,export,Cancelled
from model import State,load,save

def make_wave(path,frames=5000,ch=2,rate=48000,width=2):
    with wave.open(str(path),"wb") as f:
        f.setnchannels(ch);f.setsampwidth(width);f.setframerate(rate)
        scale=(1<<(width*8-1))
        data=bytearray()
        for i in range(frames):
            x=round(.25*scale*math.sin(2*math.pi*1000*i/rate))
            for _ in range(ch):data.extend((x+128).to_bytes(1,"little") if width==1 else x.to_bytes(width,"little",signed=True))
        f.writeframes(data)

class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.native=Native()
    def test_response_and_latency(self):
        s=State();s.master=100;s.headroom=False;s.gains[5]=6
        db,trim=self.native.response(s,48000,[1000]);self.assertAlmostEqual(db[0],6,places=3);self.assertEqual(trim,0)
        with Engine(self.native,48000,2,s) as e:
            self.assertEqual(e.latency,144)
            buf,m=e.process([.1,.1]*2048)
            self.assertTrue(all(math.isfinite(x) for x in buf));self.assertGreater(m.peak_l,0)
    def test_invalid_and_bypass(self):
        s=State.validated({"master":float("nan"),"gains":[float("inf")]*10})
        self.assertEqual(s.master,70);self.assertEqual(s.gains,[0]*10)
        s.bypass=True;s.gains=[12]*10;s.master=100
        with Engine(self.native,48000,1,s) as e:
            out,m=e.process([.2]*1000)
            self.assertAlmostEqual(out[500],.2,places=6)
    def test_pcm_widths(self):
        for w in (1,2,3,4):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/"sample.wav";make_wave(p,frames=300,ch=1,width=w)
                i=inspect(p);x=[v for b in blocks(i) for v in b]
                self.assertEqual(len(x),300);self.assertAlmostEqual(max(x),.25,delta=.009)
    def test_export_matches_length_and_signal(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"sample.wav";dst=Path(d)/"render.wav";make_wave(src,frames=5000,ch=2)
            s=State();s.master=100;s.headroom=False
            info=inspect(src);events=[]
            export(self.native,info,s,dst,threading.Event(),lambda f,m:events.append(f))
            out=inspect(dst);self.assertEqual((out.rate,out.channels,out.width,out.frames),(48000,2,3,5000))
            original=[x for b in blocks(info) for x in b];processed=[x for b in blocks(out) for x in b]
            self.assertLess(max(abs(a-b) for a,b in zip(original,processed)),4e-7)
            self.assertEqual(events[-1],1);self.assertFalse(list(Path(d).glob(".blackfx-render-*")))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"sample.wav";make_wave(src)
            original=src.read_bytes();info=inspect(src)
            with self.assertRaises(FileExistsError):export(self.native,info,State(),src,threading.Event())
            dst=Path(d)/"other.wav";dst.write_bytes(b"do not overwrite")
            with self.assertRaises(FileExistsError):export(self.native,info,State(),dst,threading.Event())
            self.assertEqual(src.read_bytes(),original);self.assertEqual(dst.read_bytes(),b"do not overwrite")
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"sample.wav";dst=Path(d)/"render.wav";make_wave(src)
            stop=threading.Event();stop.set()
            with self.assertRaises(Cancelled):export(self.native,inspect(src),State(),dst,stop)
            self.assertFalse(dst.exists());self.assertFalse(list(Path(d).glob(".blackfx-render-*")))
    def test_truncated_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.wav";make_wave(p);p.write_bytes(p.read_bytes()[:-41])
            with self.assertRaises(ValueError):inspect(p)
    def test_profile(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"settings.json";s=State();s.compressor=True;s.ratio=3.5;s.gains[2]=-3
            save(s,{"test":asdict(s)},p);state,presets=load(p)
            self.assertEqual(asdict(state),asdict(s));self.assertIn("test",presets)
    def test_gui(self):
        import tkinter as tk
        try:r=tk.Tk();r.destroy()
        except tk.TclError:self.skipTest("Sin pantalla")
        from main import App
        with tempfile.TemporaryDirectory() as d:
            a=App(self.native,Path(d)/"settings.json")
            try:
                a.geometry("1000x700");a.update()
                a.gains[5].set(6);a.band_change(5);a.update()
                self.assertEqual(a.state.gains[5],6)
                a.f.set("1300");a.q.set("2");a.edit_band();a.update()
                self.assertEqual(a.state.freqs[5],1300)
                a.comp.set(True);a.changed();a.update();self.assertTrue(a.state.compressor)
                a.close()
            finally:
                try:a.destroy()
                except tk.TclError:pass
    @unittest.skipUnless(os.name=="nt","WASAPI solo Windows")
    def test_wasapi_open_if_endpoint_available(self):
        # No audio is played or captured. CI runners may lack physical endpoints.
        try:audio=Audio(self.native,48000,2)
        except NativeError as e:self.skipTest(str(e))
        audio.close()

if __name__=="__main__":unittest.main()
