import tkinter as tk
BG="#0B0D15"; PANEL="#141924"; PANEL2="#222B3D"; LINE="#293449"
TEXT="#F2F5FD"; SUB="#AAB8CC"; ACCENT="#63E6CD"; DANGER="#FF9988"

class Fader(tk.Canvas):
    """Canvas control with pointer and keyboard access; no third-party theme."""
    def __init__(self,parent,var,lo,hi,command,vertical=False,neutral=None,step=1):
        super().__init__(parent,bg=PANEL,highlightthickness=0,takefocus=1,
                         width=39 if vertical else 100,height=113 if vertical else 19,cursor="hand2")
        self.var,self.lo,self.hi,self.command,self.vertical,self.step=var,lo,hi,command,vertical,step
        self.neutral=lo if neutral is None else neutral
        self.bind("<Configure>",lambda e:self.redraw())
        self.bind("<Button-1>",self.move);self.bind("<B1-Motion>",self.move)
        self.bind("<Double-Button-1>",lambda e:self.change(self.neutral))
        self.bind("<FocusIn>",lambda e:self.redraw());self.bind("<FocusOut>",lambda e:self.redraw())
        for key,direction in (("Left",-1),("Down",-1),("Right",1),("Up",1)):
            self.bind("<"+key+">",lambda e,d=direction:self.change(self.var.get()+d*self.step))
        self.bind("<Home>",lambda e:self.change(self.lo));self.bind("<End>",lambda e:self.change(self.hi))
        self.trace=self.var.trace_add("write",lambda *a:self.redraw())
        self.bind("<Destroy>",self.dispose)
    def dispose(self,event):
        if event.widget==self:
            try:self.var.trace_remove("write",self.trace)
            except tk.TclError:pass
    def change(self,value):
        value=max(self.lo,min(self.hi,round((value-self.lo)/self.step)*self.step+self.lo))
        self.var.set(value);self.command(value)
        return "break"
    def move(self,event):
        self.focus_set()
        span=max(1,(self.winfo_height() if self.vertical else self.winfo_width())-18)
        t=(event.y-9)/span if self.vertical else (event.x-9)/span
        self.change(self.lo+(self.hi-self.lo)*(1-t if self.vertical else t))
    def redraw(self):
        w,h=self.winfo_width(),self.winfo_height()
        if w<10 or h<10:return
        self.delete("all")
        v=max(0,min(1,(self.var.get()-self.lo)/(self.hi-self.lo)))
        n=max(0,min(1,(self.neutral-self.lo)/(self.hi-self.lo)))
        color=ACCENT if self.focus_get()==self else "#B4C1D4"
        if self.vertical:
            x=w/2;end=h-9;y=end-(h-18)*v;ny=end-(h-18)*n
            self.create_line(x,9,x,end,fill="#303B4E",width=5,capstyle="round")
            self.create_line(x,ny,x,y,fill=ACCENT,width=5,capstyle="round")
            self.create_line(x-12,ny,x+12,ny,fill="#556579")
            self.create_rectangle(x-12,y-6,x+12,y+6,fill="#A9B9CE",outline=color,width=1)
            self.create_line(x-8,y,x+8,y,fill="#2A4351",width=2)
        else:
            y=h/2;x=9+(w-18)*v;nx=9+(w-18)*n
            self.create_line(9,y,w-9,y,fill="#303B4E",width=5,capstyle="round")
            self.create_line(nx,y,x,y,fill=ACCENT,width=5,capstyle="round")
            self.create_oval(x-6,y-6,x+6,y+6,fill=ACCENT,outline=color,width=1)


