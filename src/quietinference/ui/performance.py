"""Tk panel for discrete LM Studio measurements, aligned to the hardware chart."""
import csv
import math
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from collections import deque
from ..inference.lmstudio import Monitor
from ..inference.metrics import Metric
from ..inference.omlx import OMLXMonitor
from .theme import BG, PANEL, FG, MUTED, GRID

COLORS={'reported':'#69bafa','decode':'#c3a6ff','prefill':'#78d9b2','effective_prefill':'#ffb767'}
NAMES={'reported':'LM reported','decode':'Native decode','prefill':'Native prefill','effective_prefill':'Effective prompt/TTFT', 'omlx_reported':'oMLX request decode','omlx_decode':'DB interval decode','omlx_prefill':'DB interval prefill','omlx_cache':'DB interval cache hit'}
COLORS.update(omlx_reported='#69bafa',omlx_decode='#c3a6ff',omlx_prefill='#78d9b2',omlx_cache='#ffb767')
CLI_KINDS=('reported','decode','prefill','effective_prefill')
OMLX_KINDS=('omlx_reported','omlx_decode','omlx_prefill','omlx_cache')
GEN_KINDS=('reported','decode','omlx_reported','omlx_decode')

class LMPanel:
    def __init__(self,parent,app,demo):
        self.app=app
        self.demo=demo
        self.monitor=None
        self.events=deque(maxlen=20000)
        self.latest={}
        self.last_demo=0
        self.enabled=demo
        self.frame=ttk.Frame(parent)
        self.frame.pack(fill='x',pady=(8,0))
        header=ttk.Frame(self.frame)
        header.pack(fill='x')
        ttk.Label(header,text='LM Studio · prediction performance',font=('Helvetica',14,'bold')).pack(side='left')
        ttk.Button(header,text='Export LM metrics CSV',command=self.export).pack(side='right')
        self.source=tk.StringVar(value='oMLX logs + DB')
        self.source_select=ttk.Combobox(header,textvariable=self.source,values=('oMLX logs + DB','LM Studio CLI'),state='disabled' if demo else 'readonly',width=19)
        self.source_select.pack(side='right',padx=5)
        self.source_select.bind('<<ComboboxSelected>>',lambda _:self.refresh_source())
        self.toggle=ttk.Button(header,text='Stop monitoring' if demo else 'Connect LM Studio',command=self.change)
        self.toggle.pack(side='right',padx=5)
        self.status=tk.StringVar(value='Simulation · no LM Studio connection' if demo else 'Optional local diagnostics · click Connect to start')
        ttk.Label(self.frame,textvariable=self.status,foreground=MUTED,wraplength=1050).pack(anchor='w')
        self.readings=ttk.Frame(self.frame)
        self.readings.pack(fill='x')
        self.labels={}
        self.refresh_source()
        self.detail=tk.StringVar(value='Last prediction: —')
        ttk.Label(self.frame,textvariable=self.detail,foreground=MUTED,wraplength=1050).pack(anchor='w')
        self.canvas=tk.Canvas(self.frame,bg=PANEL,highlightthickness=0,height=140)
        self.canvas.pack(fill='x',pady=(4,0))
        self.canvas.bind('<Configure>',lambda _:self.draw())
        legend=ttk.Frame(self.frame)
        legend.pack(fill='x')
        self.legend=ttk.Label(legend,text='',foreground=MUTED)
        self.legend.pack(side='left')
        self.show_proxy=tk.BooleanVar(value=False)
        self.proxy_toggle=ttk.Checkbutton(legend,text='Plot prompt/TTFT estimate',variable=self.show_proxy,command=self.draw)
        self.proxy_toggle.pack(side='right')
        self.refresh_source()
    def kinds(self):
        return OMLX_KINDS if self.source.get()=='oMLX logs + DB' else CLI_KINDS
    def refresh_source(self):
        for child in self.readings.winfo_children():
            child.destroy()
        self.labels={}
        for i,k in enumerate(self.kinds()):
            self.readings.columnconfigure(i,weight=1)
            f=ttk.Frame(self.readings)
            f.grid(row=0,column=i,sticky='nsew',padx=(0,5))
            unit='%' if k=='omlx_cache' else 'tok/s'
            ttk.Label(f,text=NAMES[k]+' · '+unit,foreground=COLORS[k]).pack(anchor='w')
            v=ttk.Label(f,text='—',font=('Helvetica',12,'bold'))
            v.pack(anchor='w')
            self.labels[k]=v
        if hasattr(self,'legend'):
            native=self.kinds()==OMLX_KINDS
            self.legend.config(text='● Request decode   ◆ DB interval decode   ● DB interval prefill · completed requests' if native else '● Reported    ◆ Native decode    ● Native prefill · completed requests')
            if native:
                self.proxy_toggle.pack_forget()
            else:
                self.proxy_toggle.pack(side='right')
            self.detail.set('Last prediction: —')
            self.draw()
    def change(self):
        if self.enabled:
            self.enabled=False
            if not self.demo:
                self.source_select.config(state='readonly')
            if self.monitor:
                self.monitor.close()
                self.monitor=None
            self.status.set('Stopped · historical measurements retained')
            self.toggle.config(text='Connect LM Studio' if not self.demo else 'Resume simulation')
        else:
            self.enabled=True
            self.toggle.config(text='Stop monitoring')
            if not self.demo:
                self.source_select.config(state='disabled')
                self.monitor=OMLXMonitor() if self.kinds()==OMLX_KINDS else Monitor()
    def tick(self,now):
        items=[]
        if self.enabled and self.demo:
            if now-self.last_demo>=12 and now-self.app.start>=5:
                self.last_demo=now
                cap=min(self.app.agent.cap,38)
                wall=time.time()
                speed=15+cap*.65
                prefill=120+cap*11
                items=[Metric(wall,now,'omlx_reported',speed,'Simulated 70B',4000,None,4000/prefill,250,250/speed+4000/prefill,visible_ttft=4000/prefill,finish_reason='stop'),Metric(wall,now,'omlx_decode',speed+2,'Simulated 70B',250,250/(speed+2),requests=1,interval_seconds=5),Metric(wall,now,'omlx_prefill',prefill,'Simulated 70B',400,400/prefill,cached_tokens=3600,requests=1,interval_seconds=5),Metric(wall,now,'omlx_cache',90,'Simulated 70B',4000,cached_tokens=3600,requests=1,interval_seconds=5)]
            self.status.set('Simulation · no LM Studio connection')
        elif self.monitor:
            items=self.monitor.drain()
            self.status.set(' | '.join(self.monitor.status.values())+(f' | dropped {self.monitor.dropped} events' if self.monitor.dropped else ''))
        for m in items:
            self.events.append(m)
            self.latest[m.kind]=m
        for k,m in self.latest.items():
            if k not in self.labels:
                continue
            age=max(0,int(now-m.mono))
            name=m.model or 'unknown model'
            name=name if len(name)<=24 else name[:21]+'…'
            if m.requests is not None:
                name=f'{m.requests} request(s) · DB delta'
            self.labels[k].config(text=(f'{m.rate:,.1f}' if m.rate is not None else '—')+f'  ·  {age}s ago\n{name}')
        m=self.latest.get('omlx_reported' if self.kinds()==OMLX_KINDS else 'reported')
        if m:
            def fmt(v,suffix=''):
                return '—' if v is None else f'{v:,g}'+suffix
            name=m.model or 'unknown model'
            name=name if len(name)<=30 else name[:27]+'…'
            extra=f'  |  visible TTFT {fmt(m.visible_ttft," s")}  |  {m.finish_reason}' if m.kind=='omlx_reported' else ''
            self.detail.set(f'Last prediction: {name}  |  TTFT {fmt(m.ttft," s")}  |  prompt {fmt(m.tokens)}  |  output {fmt(m.output_tokens)}  |  total {fmt(m.total_seconds," s")}'+extra)
        self.draw()
    def draw(self):
        c=self.canvas
        c.delete('all')
        w=c.winfo_width()
        h=c.winfo_height()
        if w<100 or h<90:
            return
        l,r,t,b=62,w-62,22,h-28
        start,end=self.app.chart_bounds()
        rows=[m for m in self.events if start<=m.mono<=end and m.rate is not None and m.kind in self.kinds() and m.kind!='omlx_cache' and (m.kind!='effective_prefill' or self.show_proxy.get())]
        left=[m.rate for m in rows if m.kind in GEN_KINDS]
        right=[m.rate for m in rows if m.kind in ('prefill','effective_prefill','omlx_prefill')]
        lm=max(20,math.ceil(max(left or [0])/20)*20)
        rm=max(100,math.ceil(max(right or [0])/100)*100)
        c.create_text(l,t-11,text='Generation tok/s',anchor='w',fill=COLORS['reported'])
        c.create_text(r,t-11,text='Prompt tok/s',anchor='e',fill=COLORS['prefill'])
        for i in range(5):
            f=i/4
            yy=b-f*(b-t)
            xx=l+f*(r-l)
            c.create_line(l,yy,r,yy,fill=GRID)
            c.create_line(xx,t,xx,b,fill=GRID)
            c.create_text(l-7,yy,text=f'{lm*f:g}',anchor='e',fill=MUTED)
            c.create_text(r+7,yy,text=f'{rm*f:g}',anchor='w',fill=MUTED)
            c.create_text(xx,b+12,text=time.strftime('%H:%M:%S',time.localtime(time.time()-(time.monotonic()-(start+f*(end-start))))),fill=MUTED)
        for m in rows:
            xx=l+(m.mono-start)/(end-start)*(r-l)
            scale=lm if m.kind in GEN_KINDS else rm
            yy=b-m.rate/scale*(b-t)
            color=COLORS[m.kind]
            if m.kind in ('decode','omlx_decode'):
                c.create_polygon(xx,yy-5,xx+5,yy,xx,yy+5,xx-5,yy,fill=color)
            elif m.kind=='effective_prefill':
                c.create_oval(xx-4,yy-4,xx+4,yy+4,outline=color,width=2)
            else:
                c.create_oval(xx-3,yy-3,xx+3,yy+3,fill=color,outline='')
        if not rows:
            c.create_text((l+r)/2,(t+b)/2,text='No prediction timing samples in this window',fill=MUTED)
    def export(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='lm-studio-metrics.csv',filetypes=[('CSV','*.csv')])
        if not path:
            return
        try:
            with open(path,'w',newline='') as f:
                writer=csv.writer(f)
                writer.writerow(['timestamp_local','elapsed_s','metric','value','unit','model','token_count','phase_seconds_or_ttft','ttft_s','output_tokens','total_seconds','runtime_task','cached_tokens','requests_in_delta','visible_ttft_s','finish_reason','poll_interval_s','simulated'])
                for m in self.events:
                    # Prefix potentially formula-like model identifiers for spreadsheet safety.
                    model=m.model if not m.model.startswith(('=','+','-','@','\t','\r','\n')) else "'"+m.model
                    writer.writerow([time.strftime('%Y-%m-%dT%H:%M:%S%z',time.localtime(m.wall)),round(m.mono-self.app.start,3),m.kind,m.rate,'percent' if m.kind=='omlx_cache' else 'tokens/s',model,m.tokens,m.seconds,m.ttft,m.output_tokens,m.total_seconds,m.task,m.cached_tokens,m.requests,m.visible_ttft,m.finish_reason,m.interval_seconds,self.demo])
        except OSError as e:
            messagebox.showerror('CSV export failed',str(e))
    def close(self):
        if self.monitor:
            self.monitor.close()
            self.monitor=None
        if not self.demo:
            self.source_select.config(state='readonly')
