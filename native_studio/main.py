"""BlackFX Studio Native preview — local WAV playback/export, original C++ DSP."""
import argparse, copy, json, logging, math, os, queue, sys, threading, tempfile, tkinter as tk
from dataclasses import asdict
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
from controls import Fader,BG,PANEL,PANEL2,LINE,TEXT,SUB,ACCENT,DANGER
from model import State,FREQS,HOME,load,save,SETTINGS
from native_api import Native,NativeError
from presets import PRESETS
from player import Job
from wave_io import inspect
from windows_endpoint import output as default_output

def hz_label(f):return f"{f/1000:g}k" if f>=1000 else f"{f:g}"
def db_value(v):return max(-70,20*math.log10(max(v,1e-10)))

class App(tk.Tk):
    def __init__(self,native,settings=SETTINGS):
        super().__init__();self.native=native;self.settings=settings
        self.state,self.presets=load(settings);self.job=Job(native);self.info=None;self.closing=False
        self.selected=5;self.sync=False;self.graph_job=None;self.save_job=None
        self.poll_job=None;self.endpoint_q=queue.Queue(maxsize=1);self.endpoint_pending=False
        self.title("BlackFX Studio 5.0 | Native Engine Preview")
        self.geometry(f"{min(1200,self.winfo_screenwidth()-40)}x{min(830,self.winfo_screenheight()-65)}")
        self.minsize(860,590);self.configure(bg=BG)
        self.status=tk.StringVar(value="MOTOR LISTO")
        self.source=tk.StringVar(value="Ningún archivo seleccionado")
        self.output_text=tk.StringVar(value="Consultando salida de Windows…")
        self.info_text=tk.StringVar(value="Abre un WAV PCM mono o estéreo. No procesa aún el sonido de otras aplicaciones.")
        self.gains=[tk.DoubleVar(value=x) for x in self.state.gains]
        self.vars={k:tk.DoubleVar(value=getattr(self.state,k)) for k in ("bass","clarity","preamp","master","width","balance","threshold","ratio","attack_ms","release_ms","ceiling")}
        self.headroom=tk.BooleanVar(value=self.state.headroom);self.bypass=tk.BooleanVar(value=self.state.bypass)
        self.comp=tk.BooleanVar(value=self.state.compressor)
        self.preset=tk.StringVar(value="Personalizado")
        self.f=tk.StringVar();self.q=tk.StringVar();self.band_name=tk.StringVar()
        self.trim=tk.StringVar(value="Margen estimado 0.0 dB")
        self.progress=tk.DoubleVar(value=0);self.progress_label=tk.StringVar(value="00:00 / 00:00")
        self.metertext=tk.StringVar(value="L —  R — dBFS")
        self.dyntext=tk.StringVar(value="Compresión —  |  Limitación —")
        self.style();self.build();self.select(self.selected);self.draw()
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.refresh_endpoint();self.poll()
    def style(self):
        style=ttk.Style(self)
        try:style.theme_use("clam")
        except tk.TclError:pass
        style.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=TEXT,arrowcolor=ACCENT,
                        bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,padding=7)
        style.map("TCombobox",fieldbackground=[("readonly",PANEL2)],foreground=[("readonly",TEXT)],
                  selectbackground=[("readonly",PANEL2)],selectforeground=[("readonly",TEXT)])
        style.configure("Native.Horizontal.TProgressbar",background=ACCENT,troughcolor="#232C3D",bordercolor=PANEL,lightcolor=ACCENT,darkcolor=ACCENT)
        style.configure("Vertical.TScrollbar",background=PANEL2,troughcolor=BG,bordercolor=BG,arrowcolor=SUB)
    def label(self,p,text="",**kwargs):
        opts=dict(text=text,bg=PANEL,fg=TEXT,font=("Segoe UI",10));opts.update(kwargs);return tk.Label(p,**opts)
    def button(self,p,text,cmd,primary=False):
        return tk.Button(p,text=text,command=cmd,bg=ACCENT if primary else PANEL2,fg="#0B211F" if primary else TEXT,
             activebackground="#40605D",activeforeground=TEXT,relief="flat",bd=0,highlightthickness=0,padx=13,pady=8,
             font=("Segoe UI",10,"bold"),disabledforeground="#6E7C8B",cursor="hand2")
    def check(self,p,text,var,cmd):
        return tk.Checkbutton(p,text=text,variable=var,command=cmd,bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL,activeforeground=TEXT,
                              font=("Segoe UI",10),anchor="w")
    def panel(self,parent,title):
        p=tk.Frame(parent,bg=PANEL,highlightbackground=LINE,highlightthickness=1);p.pack(fill="x",pady=(0,10))
        self.label(p,title,font=("Segoe UI",12,"bold")).pack(anchor="w",padx=14,pady=(12,6))
        inn=tk.Frame(p,bg=PANEL);inn.pack(fill="both",expand=True,padx=14,pady=(0,13));return inn
    def build(self):
        head=tk.Frame(self,bg=BG);head.pack(fill="x",padx=20,pady=(14,8))
        brand=tk.Frame(head,bg=BG);brand.pack(side="left")
        self.label(brand,"BLACK",bg=BG,font=("Segoe UI",25,"bold")).pack(side="left")
        self.label(brand,"FX",bg=BG,fg=ACCENT,font=("Segoe UI",25,"bold")).pack(side="left")
        self.label(brand,"  NATIVE / 5.0",bg=BG,fg=SUB,font=("Segoe UI",11,"bold")).pack(side="left",pady=(8,0))
        tag=tk.Frame(head,bg=BG);tag.pack(side="right")
        self.label(tag,textvariable=self.status,bg=BG,fg=ACCENT,font=("Segoe UI",11,"bold"),anchor="e").pack(fill="x")
        self.label(tag,"Vista previa · audio de archivo",bg=BG,fg=SUB,font=("Segoe UI",9),anchor="e").pack(fill="x")
        self.viewport=tk.Canvas(self,bg=BG,highlightthickness=0)
        sb=ttk.Scrollbar(self,orient="vertical",command=self.viewport.yview);sb.pack(side="right",fill="y",padx=(0,6))
        self.viewport.configure(yscrollcommand=sb.set);self.viewport.pack(side="left",fill="both",expand=True,padx=(18,2),pady=(0,12))
        body=tk.Frame(self.viewport,bg=BG);win=self.viewport.create_window(0,0,window=body,anchor="nw")
        body.bind("<Configure>",lambda e:self.viewport.configure(scrollregion=self.viewport.bbox("all")))
        self.viewport.bind("<Configure>",lambda e:self.viewport.itemconfigure(win,width=e.width))
        self.bind_all("<MouseWheel>",lambda e:self.viewport.yview_scroll(-int(e.delta/120),"units") if not isinstance(e.widget,Fader) else None)
        src=self.panel(body,"Reproducción y exportación")
        top=tk.Frame(src,bg=PANEL);top.pack(fill="x")
        left=tk.Frame(top,bg=PANEL);left.pack(side="left",fill="x",expand=True)
        self.label(left,textvariable=self.source,font=("Segoe UI",12,"bold"),anchor="w",wraplength=560,justify="left").pack(fill="x")
        self.label(left,textvariable=self.info_text,fg=SUB,wraplength=560,anchor="w",justify="left").pack(fill="x")
        actions=tk.Frame(top,bg=PANEL);actions.pack(side="right")
        self.open_button=self.button(actions,"Abrir WAV",self.open);self.open_button.pack(side="left",padx=3)
        self.play_button=self.button(actions,"Reproducir",self.play,True);self.play_button.pack(side="left",padx=3)
        self.stop_button=self.button(actions,"Detener",self.stop);self.stop_button.pack(side="left",padx=3)
        self.export_button=self.button(actions,"Exportar",self.export);self.export_button.pack(side="left",padx=3)
        pr=tk.Frame(src,bg=PANEL);pr.pack(fill="x",pady=(10,0))
        ttk.Progressbar(pr,variable=self.progress,maximum=1,style="Native.Horizontal.TProgressbar").pack(side="left",fill="x",expand=True)
        self.label(pr,textvariable=self.progress_label,fg=SUB,font=("Consolas",10)).pack(side="right",padx=(10,0))
        mrow=tk.Frame(src,bg=PANEL);mrow.pack(fill="x",pady=(6,0))
        ml=tk.Frame(mrow,bg=PANEL);ml.pack(side="left",fill="x",expand=True)
        self.label(ml,textvariable=self.output_text,fg=SUB,anchor="w",wraplength=535,justify="left").pack(fill="x")
        self.label(ml,textvariable=self.dyntext,fg=ACCENT,font=("Consolas",10),anchor="w").pack(fill="x")
        mr=tk.Frame(mrow,bg=PANEL);mr.pack(side="right",fill="y")
        self.meter=tk.Canvas(mr,bg="#090F19",height=44,width=290,highlightthickness=0);self.meter.pack(fill="x")
        self.meter.bind("<Configure>",lambda e:self.paint_meter(0,0))
        self.label(mr,textvariable=self.metertext,fg=SUB,font=("Consolas",9),anchor="e").pack(fill="x")
        preset=self.panel(body,"Perfil")
        row=tk.Frame(preset,bg=PANEL);row.pack(fill="x")
        self.combo=ttk.Combobox(row,textvariable=self.preset,state="readonly",values=list(PRESETS)+list(self.presets));self.combo.pack(side="left",fill="x",expand=True,padx=(0,8))
        self.combo.bind("<<ComboboxSelected>>",lambda e:self.choose())
        self.button(row,"Guardar",self.save_preset).pack(side="left",padx=3);self.button(row,"Plano",self.reset).pack(side="left",padx=3)
        self.check(row,"A/B original",self.bypass,self.changed).pack(side="right",padx=(10,0))
        layout=tk.Frame(body,bg=BG);layout.pack(fill="x")
        layout.grid_columnconfigure(0,weight=3,minsize=480);layout.grid_columnconfigure(1,weight=2,minsize=300)
        eq=tk.Frame(layout,bg=BG);eq.grid(row=0,column=0,sticky="nsew",padx=(0,10))
        right=tk.Frame(layout,bg=BG);right.grid(row=0,column=1,sticky="nsew")
        eqp=self.panel(eq,"Ecualizador paramétrico")
        self.graph=tk.Canvas(eqp,bg="#090F19",height=180,highlightthickness=0)
        self.graph.pack(fill="x");self.graph.bind("<Configure>",lambda e:self.draw())
        self.graph.bind("<Button-1>",self.graph_edit);self.graph.bind("<B1-Motion>",self.graph_edit);self.graph.bind("<ButtonRelease-1>",lambda e:setattr(self,"drag",None));self.drag=None
        bands=tk.Frame(eqp,bg=PANEL);bands.pack(fill="x",pady=(7,0));self.glabels=[];self.flabels=[]
        for i,v in enumerate(self.gains):
            col=tk.Frame(bands,bg=PANEL);col.pack(side="left",expand=True,fill="both")
            gl=self.label(col,f"{v.get():+.0f}",font=("Consolas",10,"bold"));gl.pack();self.glabels.append(gl)
            Fader(col,v,-12,12,lambda _v,i=i:self.band_change(i),vertical=True,neutral=0).pack()
            fl=self.label(col,hz_label(self.state.freqs[i]),fg=SUB,font=("Segoe UI",9),cursor="hand2");fl.pack();fl.bind("<Button-1>",lambda e,i=i:self.select(i));self.flabels.append(fl)
        self.label(eqp,textvariable=self.trim,fg=ACCENT,font=("Consolas",10),anchor="w").pack(fill="x",pady=(9,0))
        self.label(eqp,"Curva lineal estimada; no incluye compresor ni limitador.",fg=SUB,font=("Segoe UI",9),anchor="w").pack(fill="x")
        detail=self.panel(eq,"Edición de banda")
        r=tk.Frame(detail,bg=PANEL);r.pack(fill="x")
        self.label(r,textvariable=self.band_name,fg=ACCENT,font=("Consolas",10,"bold")).pack(side="left",padx=(0,8))
        for name,var,width in (("Hz",self.f,8),("Q",self.q,5)):
            self.label(r,name,fg=SUB).pack(side="left")
            entry=tk.Entry(r,textvariable=var,width=width,bg=PANEL2,fg=TEXT,insertbackground=TEXT,relief="flat",font=("Consolas",11));entry.pack(side="left",padx=5,ipady=6);entry.bind("<Return>",lambda e:self.edit_band())
        self.button(r,"Aplicar",self.edit_band).pack(side="left",padx=4)
        self.button(r,"Reset",self.reset_band).pack(side="left",padx=3)
        fx=self.panel(right,"Procesamiento")
        for spec in (("master","Nivel de escucha",0,100,70,"%",1),("preamp","Preamp",-24,6,0," dB",.5),("bass","Graves",-12,12,0," dB",.5),("clarity","Claridad",-12,12,0," dB",.5),("width","Amplitud estéreo",0,150,100,"%",1),("balance","Balance L/R",-100,100,0,"",1)):
            self.slider(fx,*spec)
        self.check(fx,"Margen automático",self.headroom,self.changed).pack(anchor="w")
        dyn=self.panel(right,"Dinámica")
        self.check(dyn,"Compresor estéreo enlazado",self.comp,self.changed).pack(anchor="w",pady=(0,4))
        for spec in (("threshold","Umbral",-48,0,-18," dB",1),("ratio","Ratio",1,12,2,":1",.5),("attack_ms","Ataque",1,100,10," ms",1),("release_ms","Relajación",20,1000,150," ms",10),("ceiling","Limitador · techo",-6,-.1,-1," dBFS",.1)):
            self.slider(dyn,*spec)
        self.label(dyn,"Limitador de picos siempre activo, 3 ms de anticipación. No es un limitador true peak.",fg=SUB,wraplength=290,justify="left",font=("Segoe UI",9)).pack(anchor="w",pady=(5,0))
        self.buttons()
    def slider(self,p,key,title,lo,hi,neutral,suffix,step):
        row=tk.Frame(p,bg=PANEL);row.pack(fill="x")
        var=self.vars[key];value=tk.StringVar(value=f"{var.get():g}{suffix}")
        var.trace_add("write",lambda *_:value.set(f"{var.get():g}{suffix}"))
        self.label(row,title).pack(side="left");self.label(row,textvariable=value,fg=ACCENT,font=("Consolas",10)).pack(side="right")
        Fader(p,var,lo,hi,lambda _v:self.changed(),neutral=neutral,step=step).pack(fill="x",pady=(0,4))
    def select(self,i):
        self.selected=i;self.band_name.set(f"Banda {i+1:02d}");self.f.set(f"{self.state.freqs[i]:g}");self.q.set(f"{self.state.qs[i]:g}")
        for j,lab in enumerate(self.flabels):lab.configure(fg=ACCENT if i==j else SUB)
        self.draw()
    def edit_band(self):
        try:
            f=float(self.f.get().replace(",","."));q=float(self.q.get().replace(",","."))
            if not math.isfinite(f) or not math.isfinite(q) or not 20<=f<=18000 or not .2<=q<=8:raise ValueError
        except ValueError:messagebox.showwarning("Banda","Frecuencia 20–18000 Hz y Q 0,2–8.",parent=self);return
        self.state.freqs[self.selected]=f;self.state.qs[self.selected]=q;self.changed();self.select(self.selected)
    def reset_band(self):
        i=self.selected;self.state.freqs[i]=FREQS[i];self.state.qs[i]=1.4;self.gains[i].set(0);self.changed();self.select(i)
    def band_change(self,i):self.changed();self.select(i)
    def changed(self):
        if self.sync:return
        self.state.gains=[v.get() for v in self.gains]
        for k,v in self.vars.items():setattr(self.state,k,v.get())
        self.state.headroom=self.headroom.get();self.state.bypass=self.bypass.get();self.state.compressor=self.comp.get()
        self.preset.set("Personalizado")
        for i,(g,f) in enumerate(zip(self.state.gains,self.state.freqs)):
            self.glabels[i].configure(text=f"{g:+.0f}");self.flabels[i].configure(text=hz_label(f))
        if self.graph_job:self.after_cancel(self.graph_job)
        self.graph_job=self.after(60,self.draw)
        self.job.update(self.state)
        if self.save_job:self.after_cancel(self.save_job)
        self.save_job=self.after(500,self.persist)
    def set_state(self,s):
        self.state=s;self.sync=True
        for v,x in zip(self.gains,s.gains):v.set(x)
        for k,v in self.vars.items():v.set(getattr(s,k))
        self.headroom.set(s.headroom);self.bypass.set(s.bypass);self.comp.set(s.compressor)
        self.sync=False;self.changed();self.select(self.selected)
    def reset(self):
        s=State();s.master=self.state.master;s.ceiling=self.state.ceiling;self.set_state(s);self.preset.set("Plano")
    def choose(self):
        name=self.preset.get();s=State()
        if name in PRESETS:
            p=PRESETS[name];s.gains=list(p["bands"]);s.bass=p["bass"]
        elif name in self.presets:s=State.validated(self.presets[name])
        else:return
        s.master=self.state.master;s.ceiling=self.state.ceiling
        self.set_state(s);self.preset.set(name)
    def save_preset(self):
        n=simpledialog.askstring("Perfil","Nombre del perfil:",parent=self)
        if not n:return
        n=n.strip()
        if not 0<len(n)<=48 or n.casefold() in {a.casefold() for a in PRESETS}:messagebox.showwarning("Perfil","Usa otro nombre (1–48 caracteres).",parent=self);return
        if n in self.presets and not messagebox.askyesno("Perfil","¿Reemplazar perfil?",parent=self):return
        if n not in self.presets and len(self.presets)>=64:messagebox.showwarning("Perfil","Límite de 64 perfiles.",parent=self);return
        self.presets[n]=asdict(self.state);self.combo.configure(values=list(PRESETS)+list(self.presets));self.preset.set(n);self.persist()
    def persist(self):
        self.save_job=None
        try:save(self.state,self.presets,self.settings)
        except OSError:logging.exception("No se guardaron los ajustes")
    def draw(self):
        if self.graph_job:
            try:self.after_cancel(self.graph_job)
            except tk.TclError:pass
            self.graph_job=None
        if not hasattr(self,"graph"):return
        c=self.graph;w,h=c.winfo_width(),c.winfo_height()
        if w<100 or h<80:return
        c.delete("all");x0,x1,y0,y1=40,w-13,12,h-28
        fs=self.info.rate if self.info else 48000;maxf=min(20000,fs*.495)
        def xx(f):return x0+(x1-x0)*math.log(max(20,min(maxf,f))/20)/math.log(maxf/20)
        def yy(g):return y0+(y1-y0)*(24-max(-36,min(24,g)))/60
        for db in (-36,-24,-12,0,12,24):
            y=yy(db);c.create_line(x0,y,x1,y,fill="#3B4A60" if db==0 else "#263449",dash=() if db==0 else (2,4))
            c.create_text(x0-6,y,text=f"{db:+g}",fill=SUB,font=("Consolas",9),anchor="e")
        for f in (31,62,125,250,500,1000,2000,4000,8000,16000):
            if f>maxf:continue
            x=xx(f);c.create_line(x,y0,x,y1,fill="#223044")
            if f in (31,125,500,2000,8000,16000):c.create_text(x,y1+13,text=hz_label(f),fill=SUB,font=("Consolas",9))
        points=[20*(maxf/20)**(i/179) for i in range(180)]
        values,trim=self.native.response(self.state,fs,points)
        pointsxy=[v for f,g in zip(points,values) for v in (xx(f),yy(g))]
        c.create_polygon(x0,yy(0),*pointsxy,x1,yy(0),fill="#183B3D",outline="")
        c.create_line(*pointsxy,fill=ACCENT,width=2.4)
        for i,(f,g) in enumerate(zip(self.state.freqs,self.state.gains)):
            if f>maxf:continue
            x,y=xx(f),yy(g);color="#F9CC82" if i==self.selected else ACCENT
            c.create_oval(x-5,y-5,x+5,y+5,outline=color,width=2,fill=BG)
        self.trim.set(f"Margen estimado −{trim:.1f} dB  ·  {fs/1000:g} kHz")
    def graph_edit(self,e):
        w,h=self.graph.winfo_width(),self.graph.winfo_height()
        if w<100 or h<80:return
        fs=self.info.rate if self.info else 48000;maxf=min(20000,fs*.495)
        f=20*(maxf/20)**max(0,min(1,(e.x-40)/(w-53)))
        if self.drag is None:self.drag=min(range(10),key=lambda i:abs(math.log(self.state.freqs[i]/f)))
        g=max(-12,min(12,round(24-60*(e.y-12)/(h-40))))
        self.gains[self.drag].set(g);self.band_change(self.drag)
    def paint_meter(self,pl,pr):
        c=self.meter;c.delete("all");w=c.winfo_width();h=c.winfo_height()
        if w<80:return
        for j,(ch,p) in enumerate((("L",pl),("R",pr))):
            y=6+j*20;start=23;end=w-12;x=start+(end-start)*(db_value(p)+70)/70
            c.create_text(7,y+7,text=ch,fill=SUB,anchor="w",font=("Consolas",10))
            c.create_rectangle(start,y,end,y+13,fill="#243044",outline="")
            c.create_rectangle(start,y,min(end,max(start,x)),y+13,fill=ACCENT if p<.9 else "#F9C46C",outline="")
            for db in (-24,-12,-6,-1):
                a=start+(end-start)*(db+70)/70;c.create_line(a,y,a,y+13,fill="#0B1421")
    def refresh_endpoint(self):
        if self.endpoint_pending:return
        self.endpoint_pending=True
        def worker():
            try:result=default_output()
            except Exception as exc:
                from windows_endpoint import Output
                result=Output("No se pudo consultar la salida",error=str(exc))
            self.endpoint_q.put(result)
        threading.Thread(target=worker,daemon=True).start()
    def open(self):
        if self.job.busy:return
        name=filedialog.askopenfilename(title="Abrir audio PCM",filetypes=[("WAV PCM","*.wav"),("Todos los archivos","*.*")],parent=self)
        if not name:return
        try:self.info=inspect(name)
        except Exception as e:messagebox.showerror("Archivo",str(e),parent=self);return
        i=self.info;self.source.set(i.path.name)
        self.info_text.set(f"{i.rate/1000:g} kHz · {i.width*8}-bit PCM · {'Estéreo' if i.channels==2 else 'Mono'} · {i.frames/i.rate:.1f} s")
        self.progress.set(0);self.progress_label.set("00:00 / "+self.duration(i.frames/i.rate));self.status.set("ARCHIVO LISTO")
        self.buttons();self.draw()
    @staticmethod
    def duration(seconds):
        seconds=int(max(0,seconds));return f"{seconds//60:02d}:{seconds%60:02d}"
    def play(self):
        if not self.info or self.job.busy:return
        if os.name!="nt":messagebox.showinfo("WASAPI","La reproducción de esta edición es para Windows; la exportación WAV funciona también aquí.",parent=self);return
        self.refresh_endpoint();self.start("play")
    def export(self):
        if not self.info or self.job.busy:return
        name=filedialog.asksaveasfilename(parent=self,title="Exportar WAV 24-bit",defaultextension=".wav",
                 initialfile=self.info.path.stem+"_BlackFX.wav",filetypes=[("WAV PCM 24-bit","*.wav")])
        if not name:return
        if Path(name).exists():messagebox.showwarning("Exportar","Elige un nombre nuevo. No se sobrescriben archivos.",parent=self);return
        self.start("export",name)
    def start(self,kind,destination=None):
        try:self.job.start(kind,self.info,self.state,destination)
        except Exception as e:messagebox.showerror("Motor",str(e),parent=self);return
        self.status.set("REPRODUCIENDO" if kind=="play" else "EXPORTANDO WAV");self.progress.set(0);self.buttons()
    def stop(self):self.job.stop();self.status.set("DETENIENDO…")
    def buttons(self):
        busy=self.job.busy
        for b in (self.open_button,):b.configure(state="disabled" if busy else "normal")
        for b in (self.play_button,self.export_button):b.configure(state="normal" if self.info and not busy else "disabled")
        self.stop_button.configure(state="normal" if busy else "disabled")
        self.play_button.configure(bg=ACCENT if self.info and not busy else PANEL2)
    def poll(self):
        self.poll_job=None
        try:
            out=self.endpoint_q.get_nowait();self.endpoint_pending=False
            self.output_text.set("Salida de Windows: "+out.name+(" (virtual)" if out.likely_virtual else ""))
        except queue.Empty:pass
        p=self.job.get_progress()
        if p:
            f,m=p;self.progress.set(f);total=self.info.frames/self.info.rate if self.info else 0
            self.progress_label.set(self.duration(total*f)+" / "+self.duration(total))
            self.paint_meter(m.peak_l,m.peak_r);self.metertext.set(f"L {db_value(m.peak_l):.1f}  R {db_value(m.peak_r):.1f} dBFS")
            self.dyntext.set(f"Compresión −{m.compressor_db:.1f} dB | Limitación −{m.limiter_db:.1f} dB")
        try:
            while True:
                event,msg=self.job.events.get_nowait();self.paint_meter(0,0);self.metertext.set("L —  R — dBFS")
                if event=="done":
                    self.status.set("EXPORTACIÓN LISTA" if msg else "REPRODUCCIÓN TERMINADA")
                    if msg and not self.closing:messagebox.showinfo("Exportación",f"Archivo WAV guardado:\n{msg}",parent=self)
                elif event=="cancelled":self.status.set("DETENIDO")
                else:
                    self.status.set("ERROR DE AUDIO");logging.error("Trabajo de audio: %s",msg)
                    if not self.closing:messagebox.showerror("BlackFX",msg,parent=self)
        except queue.Empty:pass
        self.buttons()
        if self.closing and not self.job.busy:self.finish_close();return
        self.poll_job=self.after(70,self.poll)
    def close(self):
        if self.job.busy and not messagebox.askyesno("BlackFX","¿Detener la tarea y cerrar?",parent=self):return
        self.closing=True
        if self.job.busy:self.stop()
        else:self.finish_close()
    def finish_close(self):
        for timer in (self.graph_job,self.save_job,self.poll_job):
            if timer:
                try:self.after_cancel(timer)
                except tk.TclError:pass
        self.persist();self.destroy()

def main():
    p=argparse.ArgumentParser();p.add_argument("--smoke-test",action="store_true");args=p.parse_args()
    HOME.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=HOME/"native.log",encoding="utf-8",level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    try:
        native=Native()
        if args.smoke_test:
            with tempfile.TemporaryDirectory() as d:
                app=App(native,Path(d)/"settings.json");app.after(550,app.close);app.mainloop()
        else:App(native).mainloop()
        return 0
    except Exception as exc:
        logging.exception("Inicio")
        if not args.smoke_test:
            try:
                root=tk.Tk();root.withdraw();messagebox.showerror("BlackFX Studio",str(exc),parent=root);root.destroy()
            except tk.TclError:pass
        return 1
if __name__=="__main__":sys.exit(main())
