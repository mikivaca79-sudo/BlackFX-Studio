"""One worker owns both C++ engine and native WASAPI stream. UI never blocks on audio."""
import threading, queue, time
from dataclasses import asdict
from model import State
from native_api import Audio,Engine,NativeError
from wave_io import blocks,Cancelled,export

class Job:
    def __init__(self,native):
        self.native=native;self.thread=None;self.stop_event=threading.Event()
        self.update_queue=queue.Queue(maxsize=1);self.events=queue.Queue()
        self.progress_lock=threading.Lock();self.progress=None
        self.kind=""
    @property
    def busy(self):return self.thread is not None and self.thread.is_alive()
    def update(self,state):
        if self.kind!="play" or not self.busy:return
        latest=State.validated(asdict(state))
        try:self.update_queue.get_nowait()
        except queue.Empty:pass
        try:self.update_queue.put_nowait(latest)
        except queue.Full:pass
    def _report(self,f,m):
        with self.progress_lock:self.progress=(f,m)
    def get_progress(self):
        with self.progress_lock:p=self.progress;self.progress=None;return p
    def stop(self):self.stop_event.set()
    def start(self,kind,info,state,destination=None):
        if self.busy:raise RuntimeError("Detén la tarea actual antes de comenzar otra.")
        self.kind=kind;self.stop_event.clear();self.update_queue=queue.Queue(maxsize=1)
        self.progress=None;snapshot=State.validated(asdict(state))
        def worker():
            try:
                if kind=="play":self._play(info,snapshot)
                else:export(self.native,info,snapshot,destination,self.stop_event,self._report)
                self.events.put(("done",str(destination) if kind=="export" else ""))
            except Cancelled:self.events.put(("cancelled",""))
            except Exception as exc:self.events.put(("error",str(exc)))
        self.thread=threading.Thread(target=worker,daemon=True);self.thread.start()
    def _play(self,info,state):
        with Engine(self.native,info.rate,info.channels,state) as eng, Audio(self.native,info.rate,info.channels) as out:
            sent=0
            def emit(samples):
                nonlocal sent
                if self.stop_event.is_set():raise Cancelled()
                try:eng.configure(self.update_queue.get_nowait())
                except queue.Empty:pass
                buf,m=eng.process(samples);n=len(buf)//info.channels;pos=0;last=time.monotonic()
                while pos<n:
                    if self.stop_event.is_set():raise Cancelled()
                    count=out.write(buf,pos,n-pos)
                    if count:pos+=count;last=time.monotonic()
                    elif time.monotonic()-last>3:raise NativeError("La salida de audio dejó de responder.")
                sent+=n;self._report(min(1,max(0,(sent-eng.latency)/info.frames)),m)
            for b in blocks(info):emit(b)
            emit([0.0]*(eng.latency*info.channels))
            end=time.monotonic()+3
            while out.padding()>0:
                if self.stop_event.wait(.02):raise Cancelled()
                if time.monotonic()>end:raise NativeError("No se pudo finalizar la reproducción.")
