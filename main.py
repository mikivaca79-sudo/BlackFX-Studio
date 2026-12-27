"""BlackFX Studio 4.0 Direct — user interface and managed APO controller."""
import argparse, json, logging, math, os, sys, time, tempfile, tkinter as tk
import threading, queue
from tkinter import ttk, messagebox as dialogs, simpledialog
from dataclasses import asdict
from pathlib import Path
import webbrowser
from controls import Fader,BG,PANEL,PANEL2,LINE,TEXT,SUB,ACCENT,DANGER
from engine import State,FREQS,DEFAULT_Q,HOME,load_settings,save_settings,headroom_db,response,preamp_db
from apo_backend import Backend,locate,installation,IntegrationError
from presets import PRESETS
from windows_endpoint import output as default_output
from integration import command as integration_command

URL="https://github.com/mikivaca79-sudo/BlackFX-Studio/releases/tag/v4.1.0-unified"
VERSION="4.1 Unified"
def fmtfreq(f):return f"{f/1000:g}k" if f>=1000 else f"{f:g}"

class App(tk.Tk):
    def __init__(self,backend=None,settings_path=None):
        super().__init__()
        self.title("BlackFX Studio 4.1 Unified")
        self.geometry(f"{min(1190,self.winfo_screenwidth()-50)}x{min(765,self.winfo_screenheight()-80)}")
        self.minsize(860,560);self.configure(bg=BG)
        self.settings_path=settings_path
        self.model,self.presets,self.last_enabled,auto_start=load_settings(settings_path) if settings_path else load_settings()
        self.backend=backend;self.enabled=False;self.attached=False
        self._syncing=False;self.pending=None;self.test_job=None;self.closing=False;self.selected=0
        self.last_error="";self.profile=tk.StringVar(value="Personalizado")
        self.status=tk.StringVar(value="Buscando motor…");self.detail=tk.StringVar(value="")
        self.output_text=tk.StringVar(value="Consultando salida de Windows…")
        self.output_queue=queue.Queue(maxsize=1);self.endpoint_job=None;self.endpoint_busy=False;self.output_info=None
        self.protection=tk.StringVar();self.selected_text=tk.StringVar()
        self.band_vars=[tk.DoubleVar(value=g) for g in self.model.gains]
        self.fxvars={k:tk.DoubleVar(value=getattr(self.model,k)) for k in ("bass","clarity","preamp","master","width","balance")}
        self.auto_var=tk.BooleanVar(value=auto_start)
        self.headroom=tk.BooleanVar(value=self.model.headroom);self.bypass=tk.BooleanVar(value=self.model.bypass)
        self.freq_edit=tk.StringVar(value=str(int(self.model.freqs[0])))
        self.q_edit=tk.StringVar(value=f"{self.model.qs[0]:g}")
        self.configure_style();self.build();self.refresh()
        self.poll_output()
        if auto_start and self.attached and not self.enabled:self.after(350,lambda:self.toggle() if not self.enabled and self.attached else None)
        self.protocol("WM_DELETE_WINDOW",self.close)
    def configure_style(self):
        style=ttk.Style(self)
        try:style.theme_use("clam")
        except tk.TclError:pass
        style.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=TEXT,
                        bordercolor=LINE,lightcolor=PANEL2,darkcolor=PANEL2,arrowcolor=TEXT,padding=5)
        style.map("TCombobox",fieldbackground=[("readonly",PANEL2)],foreground=[("readonly",TEXT)],
                  selectbackground=[("readonly",PANEL2)],selectforeground=[("readonly",TEXT)])
        style.configure("TNotebook",background=BG,borderwidth=0,tabmargins=(0,0,0,0),bordercolor=BG,lightcolor=BG,darkcolor=BG)
        style.configure("Vertical.TScrollbar",background=PANEL2,troughcolor=BG,bordercolor=BG,lightcolor=PANEL2,darkcolor=PANEL2,arrowcolor=SUB)
        style.layout("Direct.TNotebook.Tab",[])
    def label(self,p,text="",**kw):
        d=dict(text=text,bg=PANEL,fg=TEXT,font=("Segoe UI",10));d.update(kw);return tk.Label(p,**d)
    def button(self,p,text,cmd,primary=False):
        return tk.Button(p,text=text,command=cmd,bg=ACCENT if primary else PANEL2,
                         fg="#0C2C28" if primary else TEXT,activebackground="#39515B",
                         activeforeground=TEXT,relief="flat",bd=0,highlightthickness=0,
                         font=("Segoe UI",10,"bold"),cursor="hand2",padx=13,pady=8,disabledforeground=SUB)
    def check(self,p,text,var,cmd):
        return tk.Checkbutton(p,text=text,variable=var,command=cmd,bg=PANEL,fg=TEXT,selectcolor=PANEL2,
                              activebackground=PANEL,activeforeground=TEXT,font=("Segoe UI",10),anchor="w")
    def panel(self,p,title,fill="x"):
        outer=tk.Frame(p,bg=PANEL,highlightbackground=LINE,highlightthickness=1)
        outer.pack(fill=fill,pady=(0,10))
        self.label(outer,title,font=("Segoe UI",12,"bold")).pack(anchor="w",padx=15,pady=(11,6))
        inner=tk.Frame(outer,bg=PANEL);inner.pack(fill="both",expand=True,padx=15,pady=(0,12))
        return inner
    def build(self):
        head=tk.Frame(self,bg=BG);head.pack(fill="x",padx=20,pady=(16,10))
        brand=tk.Frame(head,bg=BG);brand.pack(side="left")
        self.label(brand,"BLACK",font=("Segoe UI",25,"bold"),bg=BG).pack(side="left")
        self.label(brand,"FX",font=("Segoe UI",25,"bold"),bg=BG,fg=ACCENT).pack(side="left")
        self.label(brand,"  STUDIO  /  4.1",bg=BG,fg=SUB,font=("Segoe UI",10,"bold")).pack(side="left",pady=(7,0))
        self.power=self.button(head,"ACTIVAR",self.toggle,True);self.power.pack(side="right")
        statusbox=tk.Frame(head,bg=BG);statusbox.pack(side="right",padx=15)
        self.label(statusbox,textvariable=self.status,bg=BG,fg=ACCENT,font=("Segoe UI",11,"bold"),anchor="e").pack(fill="x")
        self.label(statusbox,textvariable=self.output_text,bg=BG,fg=SUB,font=("Segoe UI",9),anchor="e",wraplength=445).pack(fill="x")
        nav=tk.Frame(self,bg=PANEL);nav.pack(fill="x",padx=20,pady=(0,8))
        self.tabs=ttk.Notebook(self,style="Direct.TNotebook");self.tabs.pack(fill="both",expand=True,padx=18,pady=(0,12))
        eqpage=tk.Frame(self.tabs,bg=BG);setup=tk.Frame(self.tabs,bg=BG)
        self.tabs.add(eqpage,text="Ecualizador");self.tabs.add(setup,text="Conexión")
        self.eqpage,self.setup=eqpage,setup;buttons={}
        for name,page in (("Ecualizador",eqpage),("Conexión y diagnóstico",setup)):
            b=self.button(nav,name,lambda p=page:self.tabs.select(p))
            b.pack(side="left",padx=4,pady=4);buttons[str(page)]=b
        def navchange(_=None):
            for page,b in buttons.items():
                active=self.tabs.select()==page;b.configure(bg=ACCENT if active else PANEL,fg="#0C2C28" if active else SUB)
        self.tabs.bind("<<NotebookTabChanged>>",navchange);navchange()
        # Scrolling content keeps controls accessible on 768p displays.
        self.viewport=tk.Canvas(eqpage,bg=BG,highlightthickness=0)
        sb=ttk.Scrollbar(eqpage,orient="vertical",command=self.viewport.yview);sb.pack(side="right",fill="y")
        self.viewport.configure(yscrollcommand=sb.set);self.viewport.pack(side="left",fill="both",expand=True)
        body=tk.Frame(self.viewport,bg=BG);win=self.viewport.create_window(0,0,window=body,anchor="nw")
        body.bind("<Configure>",lambda e:self.viewport.configure(scrollregion=self.viewport.bbox("all")))
        self.viewport.bind("<Configure>",lambda e:self.viewport.itemconfigure(win,width=e.width))
        def wheel(e):
            if self.tabs.select()==str(eqpage) and not isinstance(e.widget,Fader):
                self.viewport.yview_scroll(-int(e.delta/120) if getattr(e,"delta",0) else (-1 if e.num==4 else 1),"units")
        self.bind_all("<MouseWheel>",wheel);self.bind_all("<Button-4>",wheel);self.bind_all("<Button-5>",wheel)
        profile=self.panel(body,"Perfil de escucha")
        row=tk.Frame(profile,bg=PANEL);row.pack(fill="x")
        self.combo=ttk.Combobox(row,textvariable=self.profile,state="readonly",values=list(PRESETS)+list(self.presets))
        self.combo.pack(side="left",fill="x",expand=True,padx=(0,9));self.combo.bind("<<ComboboxSelected>>",lambda e:self.choose())
        self.button(row,"Guardar perfil",self.save_preset).pack(side="left",padx=(0,5))
        self.button(row,"Plano",self.reset).pack(side="left")
        self.check(row,"A/B original",self.bypass,self.changed).pack(side="right",padx=(8,0))
        layout=tk.Frame(body,bg=BG);layout.pack(fill="x")
        layout.grid_columnconfigure(0,weight=3);layout.grid_columnconfigure(1,weight=1,minsize=250)
        left=tk.Frame(layout,bg=BG);left.grid(row=0,column=0,sticky="nsew",padx=(0,10))
        right=tk.Frame(layout,bg=BG);right.grid(row=0,column=1,sticky="nsew")
        graphpanel=self.panel(left,"Respuesta de frecuencia")
        self.graph=tk.Canvas(graphpanel,bg="#0B101A",height=180,highlightthickness=0)
        self.graph.pack(fill="x");self.graph.bind("<Configure>",lambda e:self.draw())
        self.graph.bind("<Button-1>",self.graph_edit);self.graph.bind("<B1-Motion>",self.graph_edit)
        self.graph.bind("<ButtonRelease-1>",lambda e:setattr(self,"drag",None));self.drag=None
        controls=tk.Frame(graphpanel,bg=PANEL);controls.pack(fill="x",pady=(8,0))
        self.gain_labels=[];self.freq_labels=[]
        for i,var in enumerate(self.band_vars):
            col=tk.Frame(controls,bg=PANEL);col.pack(side="left",expand=True,fill="both")
            gain=self.label(col,f"{var.get():+.0f}",font=("Consolas",10,"bold"));gain.pack()
            f=Fader(col,var,-12,12,lambda v,i=i:self.band_changed(i),vertical=True,neutral=0);f.pack()
            lab=self.label(col,fmtfreq(self.model.freqs[i]),fg=SUB,font=("Segoe UI",9),cursor="hand2")
            lab.pack();lab.bind("<Button-1>",lambda e,i=i:self.select_band(i))
            self.gain_labels.append(gain);self.freq_labels.append(lab)
        self.label(graphpanel,"Curva estimada a 48 kHz · clic en una banda para editar frecuencia y Q",
                   fg=SUB,font=("Segoe UI",9)).pack(anchor="w",pady=(6,0))
        edit=self.panel(left,"Banda paramétrica")
        erow=tk.Frame(edit,bg=PANEL);erow.pack(fill="x")
        self.label(erow,textvariable=self.selected_text,fg=ACCENT,font=("Consolas",11,"bold")).pack(side="left",padx=(0,14))
        self.label(erow,"Hz",fg=SUB).pack(side="left")
        self.fentry=tk.Entry(erow,textvariable=self.freq_edit,width=9,bg=PANEL2,fg=TEXT,insertbackground=TEXT,relief="flat",font=("Consolas",11))
        self.fentry.pack(side="left",padx=7,ipady=6)
        self.label(erow,"Q",fg=SUB).pack(side="left")
        self.qentry=tk.Entry(erow,textvariable=self.q_edit,width=6,bg=PANEL2,fg=TEXT,insertbackground=TEXT,relief="flat",font=("Consolas",11))
        self.qentry.pack(side="left",padx=7,ipady=6)
        self.button(erow,"Aplicar banda",self.edit_band).pack(side="left",padx=(3,0))
        self.fentry.bind("<Return>",lambda e:self.edit_band());self.qentry.bind("<Return>",lambda e:self.edit_band())
        self.button(erow,"Reset banda",self.reset_band).pack(side="left",padx=5)
        fx=self.panel(right,"Procesamiento directo")
        for k,title,lo,hi,neutral,suffix in (
            ("master","Nivel BlackFX",0,100,100,"%"),("preamp","Preamp",-18,6,0," dB"),
            ("bass","Graves",-12,12,0," dB"),("clarity","Claridad",-12,12,0," dB"),
            ("width","Amplitud estéreo",0,150,100,"%"),("balance","Balance L / R",-100,100,0,"")):
            r=tk.Frame(fx,bg=PANEL);r.pack(fill="x",pady=(1,0))
            var=self.fxvars[k];self.label(r,title).pack(side="left")
            value=tk.StringVar(value=f"{var.get():g}{suffix}")
            var.trace_add("write",lambda *a,v=var,t=value,s=suffix:t.set(f"{v.get():g}{s}"))
            self.label(r,textvariable=value,fg=ACCENT,font=("Consolas",10)).pack(side="right")
            Fader(fx,var,lo,hi,lambda _v:self.changed(),neutral=neutral).pack(fill="x",pady=(0,4))
        self.check(fx,"Margen automático (estimado)",self.headroom,self.changed).pack(anchor="w")
        self.label(fx,textvariable=self.protection,fg=ACCENT,font=("Consolas",10),justify="left").pack(anchor="w",pady=(5,0))
        desc=self.panel(right,"Motor integrado")
        self.label(desc,"Audio directo de Windows. Sin VB-CABLE ni reenvío. El motor APO se configura desde el instalador unificado.",
                   fg=SUB,justify="left",wraplength=240).pack(anchor="w")
        self.button(desc,"Ver conexión",lambda:self.tabs.select(setup)).pack(anchor="w",pady=(8,0))
        p=self.panel(setup,"Conexión de audio")
        self.label(p,textvariable=self.detail,fg=SUB,justify="left",wraplength=910).pack(anchor="w",pady=(0,10))
        b=tk.Frame(p,bg=PANEL);b.pack(fill="x")
        self.button(b,"Conectar BlackFX",self.attach,True).pack(side="left",padx=(0,7))
        self.button(b,"Reparar / instalar motor",lambda:webbrowser.open(URL)).pack(side="left",padx=(0,7))
        self.button(b,"Configurar salida",self.configurator).pack(side="left",padx=(0,7))
        self.button(b,"Detectar",self.refresh).pack(side="left")
        self.label(p,textvariable=self.output_text,fg=ACCENT,wraplength=850,justify="left").pack(anchor="w",pady=(10,2))
        self.button(p,"Abrir sonido de Windows",self.open_sound).pack(anchor="w",pady=(3,4))
        self.check(p,"Activar BlackFX automáticamente al abrir",self.auto_var,self.save).pack(anchor="w",pady=(8,0))
        self.label(p,"El instalador conecta el motor. En una instalación nueva, confirma los altavoces físicos en el selector que aparece; "
                   "no marques micrófonos ni cables. Si cambias de dispositivo, revisa el selector solo si la prueba de audio falla.",
                   fg=SUB,wraplength=920,justify="left").pack(anchor="w",pady=(12,2))
        q=self.panel(setup,"Comprobar sonido y recuperar")
        self.label(q,"Reproduce cualquier audio que tengas abierto, a un volumen moderado. La prueba reduce 12 dB durante 4 segundos y restaura el filtro anterior. "
                   "Si no cambia, el APO no está activo en esa salida.",fg=SUB,wraplength=900,justify="left").pack(anchor="w",pady=(0,8))
        b=tk.Frame(q,bg=PANEL);b.pack(fill="x")
        self.button(b,"Probar −12 dB",self.test_audio,True).pack(side="left",padx=(0,8))
        self.button(b,"Desactivar BlackFX",self.off).pack(side="left",padx=(0,8))
        self.button(b,"Retirar integración",self.detach).pack(side="left",padx=(0,8))
        self.button(b,"Copiar diagnóstico",self.copy_diag).pack(side="left")
        q=self.panel(setup,"Salida virtual BlackFX")
        self.label(q,"Esta edición Direct no crea una salida nueva en Windows. Usa los altavoces/auriculares existentes. "
                   "La futura edición con dispositivo propio requiere un controlador firmado y validado. "
                   "El modo Direct no requiere modificar Secure Boot ni la firma de controladores.",
                   fg=SUB,wraplength=900,justify="left").pack(anchor="w")
        self.select_band(0);self.draw()
    def poll_output(self):
        if self.closing:return
        try:
            info=self.output_queue.get_nowait();self.output_info=info;self.endpoint_busy=False
            message=info.name
            if info.likely_virtual:message += " · Selecciona una salida física en Windows"
            self.output_text.set(message)
        except queue.Empty:pass
        if not self.endpoint_busy:
            self.endpoint_busy=True
            def worker():
                try:info=default_output()
                except Exception as exc:
                    from windows_endpoint import Output
                    info=Output("No se pudo consultar la salida",error=str(exc))
                self.output_queue.put(info)
            threading.Thread(target=worker,daemon=True).start()
        self.endpoint_job=self.after(3500,self.poll_output)
    def open_sound(self):
        if os.name=="nt":
            try:os.startfile("ms-settings:sound")
            except OSError as exc:self.fail(exc)
    def select_band(self,i):
        self.selected=i;self.selected_text.set(f"Banda {i+1:02d}")
        self.freq_edit.set(f"{self.model.freqs[i]:g}");self.q_edit.set(f"{self.model.qs[i]:g}")
        if hasattr(self,"freq_labels"):
            for n,lab in enumerate(self.freq_labels):lab.configure(fg=ACCENT if n==i else SUB)
        self.draw()
    def edit_band(self):
        try:
            f=float(self.freq_edit.get().replace(",","."));q=float(self.q_edit.get().replace(",","."))
            if not math.isfinite(f) or not math.isfinite(q) or not 20<=f<=18000 or not .2<=q<=8:raise ValueError
        except ValueError:dialogs.showwarning("Banda","Frecuencia 20–18000 Hz; Q 0,2–8.",parent=self);return
        self.model.freqs[self.selected]=f;self.model.qs[self.selected]=q
        self.changed();self.select_band(self.selected)
    def reset_band(self):
        i=self.selected;self.model.freqs[i]=FREQS[i];self.model.qs[i]=DEFAULT_Q;self.band_vars[i].set(0)
        self.changed();self.select_band(i)
    def band_changed(self,i):
        self.select_band(i);self.changed()
    def changed(self,*_):
        if self._syncing:return
        self.model.gains=[x.get() for x in self.band_vars]
        for k,var in self.fxvars.items():setattr(self.model,k,var.get())
        self.model.headroom=self.headroom.get();self.model.bypass=self.bypass.get()
        self.profile.set("Personalizado")
        for i,(g,f) in enumerate(zip(self.model.gains,self.model.freqs)):
            self.gain_labels[i].configure(text=f"{g:+.0f}");self.freq_labels[i].configure(text=fmtfreq(f))
        self.draw();self.schedule()
    def draw(self):
        if not hasattr(self,"graph"):return
        w,h=self.graph.winfo_width(),self.graph.winfo_height()
        if w<70 or h<60:return
        c=self.graph;c.delete("all");x0,x1,y0,y1=36,w-13,10,h-25
        def xx(f):return x0+(x1-x0)*math.log10(max(20,min(20000,f))/20)/3
        def yy(g):return y0+(y1-y0)*(24-max(-24,min(24,g)))/48
        for db in (-24,-12,0,12,24):
            y=yy(db);c.create_line(x0,y,x1,y,fill="#3B4B60" if db==0 else "#263247",dash=() if db==0 else (2,4))
            c.create_text(x0-5,y,text=f"{db:+g}",fill=SUB,font=("Consolas",9),anchor="e")
        for f in (31,62,125,250,500,1000,2000,4000,8000,16000):
            x=xx(f);c.create_line(x,y0,x,y1,fill="#222D40")
            if f in (31,125,500,2000,8000,16000):c.create_text(x,y1+13,text=fmtfreq(f),fill=SUB,font=("Consolas",9))
        fs=[20*1000**(i/179) for i in range(180)]
        values=response(self.model,fs)
        coords=[v for f,g in zip(fs,values) for v in (xx(f),yy(g))]
        c.create_polygon(x0,yy(0),*coords,x1,yy(0),fill="#193B3D",outline="")
        c.create_line(*coords,fill=ACCENT,width=2.3)
        for i,(f,g) in enumerate(zip(self.model.freqs,self.model.gains)):
            x,y=xx(f),yy(g);color="#F5CA85" if i==self.selected else ACCENT
            c.create_oval(x-5,y-5,x+5,y+5,fill=BG,outline=color,width=2)
        self.protection.set(f"Margen  −{headroom_db(self.model):.1f} dB\nNivel previo {preamp_db(self.model):+.1f} dB")
    def graph_edit(self,e):
        w,h=self.graph.winfo_width(),self.graph.winfo_height()
        if w<70 or h<60:return
        f=20*1000**max(0,min(1,(e.x-36)/(w-49)))
        if self.drag is None:self.drag=min(range(10),key=lambda i:abs(math.log(self.model.freqs[i]/f)))
        g=round(max(-12,min(12,24-48*(e.y-10)/(h-35))))
        self.band_vars[self.drag].set(g);self.band_changed(self.drag)
    def set_model(self,s):
        self.model=s;self._syncing=True
        for v,g in zip(self.band_vars,s.gains):v.set(g)
        for k,v in self.fxvars.items():v.set(getattr(s,k))
        self.headroom.set(s.headroom);self.bypass.set(s.bypass)
        self._syncing=False;self.changed();self.select_band(self.selected)
    def choose(self):
        name=self.profile.get()
        if name in PRESETS:
            p=PRESETS[name];s=State.flat();s.gains=list(p["bands"]);s.bass=p.get("bass",0);s.clarity=p.get("clarity",0)
        elif name in self.presets:s=State.from_dict(self.presets[name])
        else:return
        # Prevent surprise loudness jump when changing profiles.
        s.master=self.model.master;s.headroom=self.model.headroom;s.bypass=self.model.bypass
        self.set_model(s);self.profile.set(name)
    def reset(self):
        master=self.model.master;s=State.flat();s.master=master
        self.set_model(s);self.profile.set("Plano")
    def save_preset(self):
        name=simpledialog.askstring("Guardar perfil","Nombre del perfil:",parent=self)
        if not name:return
        name=name.strip()
        if not name or len(name)>48 or name.casefold() in {n.casefold() for n in PRESETS}:
            dialogs.showwarning("Perfil","Usa un nombre nuevo de hasta 48 caracteres.",parent=self);return
        if name in self.presets and not dialogs.askyesno("Perfil","¿Reemplazar este perfil?",parent=self):return
        if name not in self.presets and len(self.presets)>=64:
            dialogs.showwarning("Perfil","Límite de 64 perfiles.",parent=self);return
        self.presets[name]=asdict(self.model);self.combo.configure(values=list(PRESETS)+list(self.presets));self.profile.set(name);self.save()
    def save(self):
        try:
            if self.settings_path:save_settings(self.model,self.presets,self.enabled,self.settings_path,auto_start=self.auto_var.get())
            else:save_settings(self.model,self.presets,self.enabled,auto_start=self.auto_var.get())
        except OSError as exc:logging.error("Guardar ajustes: %s",exc)
    def schedule(self):
        if self.pending:self.after_cancel(self.pending)
        self.pending=self.after(160,self.flush)
    def flush(self):
        self.pending=None;self.save()
        if self.enabled and not self.test_job:
            try:self.backend.apply(self.model);self.status.set("Filtros enviados")
            except Exception as exc:self.fail(exc)
    def fail(self,exc):
        self.last_error=str(exc);logging.exception("BlackFX Direct: %s",exc)
        self.status.set("Error de integración")
        hint=" Si se denegó el permiso, cierra BlackFX y ábrelo como administrador; no cambies los permisos de Windows." if isinstance(exc,PermissionError) else ""
        self.detail.set(self.last_error+hint)
    def refresh(self):
        if self.backend is None:
            path=locate()
            if path:self.backend=Backend(path)
        self.attached=False
        if self.backend:
            try:
                self.attached=self.backend.status()
                if self.attached:
                    mode=self.backend.mode()
                    if mode=="test" and not self.test_job:
                        self.backend.disable();mode="disabled"
                        self.last_error="Se restauró una prueba interrumpida."
                    if mode!="test":self.enabled=mode=="enabled"
                    self.status.set("Prueba −12 dB" if mode=="test" else "Filtros enviados" if self.enabled else "Motor conectado")
                    self.detail.set("Integración lista. Usa la prueba −12 dB para comprobar el procesamiento real. "
                                    "Los filtros se envían a las salidas habilitadas en el motor; no se cambia la ruta de Windows.")
                else:
                    self.enabled=False
                    self.status.set("APO encontrado");self.detail.set("Motor instalado. Pulsa Conectar BlackFX para añadir solo nuestro archivo de filtros.")
            except Exception as exc:self.attached=False;self.fail(exc)
        else:
            self.enabled=False
            self.status.set("Motor no instalado");self.detail.set("Motor no detectado. Ejecuta el instalador unificado de BlackFX para instalarlo y conectarlo.")
        self.power.configure(state="normal",text="DESACTIVAR" if self.enabled else "ACTIVAR",bg=DANGER if self.enabled else ACCENT)
    def attach(self):
        if not self.backend:self.refresh()
        if not self.backend:self.tabs.select(self.setup);return
        if not dialogs.askyesno("Integrar BlackFX","BlackFX añadirá su bloque de configuración a Equalizer APO y hará una copia de seguridad. "
             "No eliminará tus otros filtros, que pueden acumular ganancia. ¿Continuar?",parent=self):return
        try:
            self.backend.attach();self.backend.disable();self.enabled=False;self.refresh()
        except Exception as exc:self.fail(exc)
    def configurator(self):
        if not self.backend:self.refresh()
        if not self.backend:self.tabs.select(self.setup);return
        found=installation()
        for name in ("DeviceSelector.exe","Configurator.exe"):
            p=(found[0] if found else self.backend.root.parent)/name
            if p.is_file() and os.name=="nt":
                try:os.startfile(str(p),cwd=str(p.parent));return
                except OSError as exc:self.fail(exc);return
        dialogs.showinfo("Selector","Abre Configurator o Device Selector de Equalizer APO desde el menú Inicio.",parent=self)
    def toggle(self):
        if self.enabled:self.off();return
        if not self.attached:
            self.tabs.select(self.setup)
            if self.backend:self.attach()
            if not self.attached:return
        try:
            self.backend.apply(self.model);self.enabled=True;self.save();self.refresh()
        except Exception as exc:self.fail(exc);self.tabs.select(self.setup)
    def off(self):
        if self.test_job:self.after_cancel(self.test_job);self.test_job=None
        if not self.backend or not self.attached:return
        try:self.backend.disable();self.enabled=False;self.save();self.refresh()
        except Exception as exc:self.fail(exc)
    def test_audio(self):
        if not self.attached:self.tabs.select(self.setup);return
        if self.test_job:return
        try:
            self.backend.apply(self.model,True,True);self.status.set("Prueba −12 dB")
            self.test_job=self.after(4000,self.finish_test)
        except Exception as exc:self.fail(exc)
    def finish_test(self):
        self.test_job=None
        try:self.backend.apply(self.model,self.enabled);self.refresh()
        except Exception as exc:self.fail(exc)
    def detach(self):
        if not self.backend or not self.attached:return
        if not dialogs.askyesno("Retirar integración","¿Quitar solo el bloque de BlackFX y conservar el resto de la configuración del motor?",parent=self):return
        if self.test_job:self.after_cancel(self.test_job);self.test_job=None
        try:self.backend.detach();self.enabled=False;self.save();self.refresh()
        except Exception as exc:self.fail(exc)
    def copy_diag(self):
        text=f"BlackFX {VERSION}\nPython {sys.version}\nMotor: {self.backend.root if self.backend else 'No detectado'}\nIntegrado: {self.attached}\nActivado desde interfaz: {self.enabled}\nEstado: {self.status.get()}\nSalida predeterminada: {self.output_text.get()}\nError Core Audio: {self.output_info.error if self.output_info else 'Sin consulta'}\n{self.detail.get()}\nÚltimo error: {self.last_error}"
        self.clipboard_clear();self.clipboard_append(text);dialogs.showinfo("Diagnóstico","Copiado al portapapeles.",parent=self)
    def close(self):
        self.closing=True
        if self.pending:self.after_cancel(self.pending);self.pending=None
        if self.test_job:self.after_cancel(self.test_job);self.test_job=None
        # APO persists independently. Deactivate on normal close, and leave host config intact.
        try:
            if self.enabled or self.status.get()=="Prueba −12 dB":
                self.backend.disable()
        except Exception as exc:
            if not dialogs.askyesno("BlackFX","No se pudo apagar el efecto. ¿Cerrar de todos modos?\n"+str(exc),parent=self):
                self.closing=False;return
        if self.endpoint_job:self.after_cancel(self.endpoint_job);self.endpoint_job=None
        self.enabled=False;self.save();self.destroy()

def main():
    ap=argparse.ArgumentParser()
    group=ap.add_mutually_exclusive_group()
    for action in ("off","detach","integrate","integrate-fresh","smoke-test"):
        group.add_argument("--"+action,action="store_const",const=action,dest="action")
    args=ap.parse_args()
    HOME.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=HOME/"blackfx-direct.log",level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s",encoding="utf-8")
    handle=None
    try:
        if os.name=="nt":
            import ctypes
            k=ctypes.WinDLL("kernel32",use_last_error=True)
            k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
            k.CreateMutexW.restype=ctypes.c_void_p
            k.CloseHandle.argtypes=[ctypes.c_void_p]
            handle=k.CreateMutexW(None,False,"Local\\BlackFXDirect4")
            if not handle:raise OSError("No se pudo crear instancia única")
            if ctypes.get_last_error()==183:
                if args.action:return 3
                root=tk.Tk();root.withdraw();dialogs.showinfo("BlackFX","BlackFX Studio ya está abierto.");root.destroy();return 0
        if args.action in ("off","detach","integrate","integrate-fresh"):
            return integration_command(args.action)
        if args.action=="smoke-test":
            with tempfile.TemporaryDirectory() as d:
                p=Path(d);(p/"config.txt").write_text("# smoke test\n",encoding="utf-8")
                b=Backend(p,p/"backup");b.attach()
                app=App(b,p/"settings.json");app.after(450,app.destroy);app.mainloop()
        else:
            app=App();app.mainloop()
        return 0
    except Exception:logging.exception("Arranque");return 1
    finally:
        if handle:k.CloseHandle(handle)
if __name__=="__main__":sys.exit(main())
