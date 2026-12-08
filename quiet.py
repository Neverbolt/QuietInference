#!/usr/bin/env python3
import argparse, csv, json, math, os, queue, selectors, shutil, signal, subprocess, sys, threading, time
from collections import deque
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from controller import Controller, Sample, Settings
from lmpanel import LMPanel

BASE=Path(__file__).resolve().parent
BG='#10151e'; PANEL='#18212e'; FG='#e5edf7'; MUTED='#a2b3c8'; GRID='#2b394b'; BLUE='#69bafa'; ORANGE='#ffb767'; GREEN='#78d9b2'; PURPLE='#c3a6ff'

def number(v, lo, hi):
    if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or not lo<=v<=hi: raise ValueError('Missing or invalid sensor')
    return float(v)

def parse_metrics(d):
    fans=d['fans']
    if len(fans)!=2: raise ValueError('Expected two fan readings on 14-inch M4 Max')
    fans=sorted(fans,key=lambda f:f['name'])
    if len({f['name'] for f in fans})!=2: raise ValueError('Duplicate fan readings')
    rpm=[number(f['rpm'],0,12000) for f in fans]
    t=d['temp']
    return rpm, Sample(max(rpm),number(d['gpu_power'],0,300),number(d['gpu_active_ratio'],0,1),number(t['gpu_temp_avg'],0,120),number(t['cpu_temp_avg'],0,120))

class Agent:
    def __init__(self):
        self.p=subprocess.Popen(['/usr/bin/sudo','-n',str(BASE/'agent')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        self.sel=selectors.DefaultSelector(); self.sel.register(self.p.stdout,selectors.EVENT_READ); self.buf=b''
        try: self.original=self.read('READY')/1000; self.cap=self.original
        except Exception: self.close(); raise
    def read(self, expected):
        deadline=time.monotonic()+5
        while b'\n' not in self.buf:
            if not self.sel.select(max(0,deadline-time.monotonic())): raise RuntimeError('GPU helper timed out')
            b=os.read(self.p.stdout.fileno(),1024)
            if not b: raise RuntimeError('GPU helper exited')
            self.buf+=b
        line,self.buf=self.buf.split(b'\n',1); text=line.decode(errors='replace')
        if not text.startswith(expected+' '): raise RuntimeError(text)
        return int(text.split()[1])
    def command(self, cmd):
        self.p.stdin.write((cmd+'\n').encode()); self.p.stdin.flush(); self.cap=self.read('OK')/1000; return self.cap
    def close(self):
        try: self.p.stdin.close()
        except Exception: pass
        try: self.p.wait(timeout=7)
        except subprocess.TimeoutExpired: pass # watchdog will restore; never SIGKILL
        self.sel.close()

class DemoAgent:
    original=75.; cap=75.
    def command(self,cmd):
        if cmd.startswith('SET '): self.cap=int(cmd.split()[1])/1000
        elif cmd in ('RESTORE','QUIT'): self.cap=self.original
        return self.cap
    def close(self): pass

class Telemetry:
    def __init__(self, path):
        self.q=queue.Queue(maxsize=1); self.error=None
        self.p=subprocess.Popen([path,'pipe','-i','2000'],stdout=subprocess.PIPE,text=True,bufsize=1)
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        try:
            for line in self.p.stdout:
                try: item=(time.monotonic(),parse_metrics(json.loads(line)))
                except (ValueError,TypeError,KeyError,AttributeError) as e: self.error=str(e); continue
                self.error=None
                try: self.q.get_nowait()
                except queue.Empty: pass
                self.q.put_nowait(item)
        finally: self.error='macmon exited; check Terminal output'
    def latest(self):
        try: return self.q.get_nowait()
        except queue.Empty: return None
    def close(self):
        if self.p.poll() is None: self.p.terminate()

class App:
    def __init__(self,root,agent,telemetry,demo):
        self.root=root; self.agent=agent; self.telemetry=telemetry; self.demo=demo
        self.mode='Monitor'; self.custom=False; self.ctrl=None; self.hist=deque(maxlen=36000); self.start=time.monotonic(); self.last_sample=None; self.last_valid=None; self.last_get=0; self.closed=False; self.failed=False; self.external=False; self.demo_rpm=0; self.demo_temp=44
        root.title('QuietInference v0.3'+(' — SIMULATION' if demo else ' — M4 Max')); root.geometry('1180x900'); root.minsize(940,810); root.configure(bg=BG)
        s=ttk.Style(); s.theme_use('clam'); s.configure('.',font=('Helvetica',11),background=BG,foreground=FG); s.configure('TFrame',background=BG); s.configure('TLabel',background=BG,foreground=FG); s.configure('TButton',background=PANEL,foreground=FG,padding=7); s.map('TButton',background=[('active',GRID)]); s.configure('TEntry',fieldbackground=PANEL,foreground=FG,insertcolor=FG); s.configure('TCombobox',fieldbackground=PANEL,foreground=FG,arrowcolor=FG); s.configure('TCheckbutton',background=BG,foreground=FG)
        outer=ttk.Frame(root,padding=18); outer.pack(fill='both',expand=True)
        top=ttk.Frame(outer);top.pack(fill='x'); ttk.Label(top,text='QuietInference',font=('Helvetica',25,'bold')).pack(side='left'); ttk.Label(top,text='SIMULATED DATA · no hardware writes' if demo else '14-inch MacBook Pro  /  Apple Silicon',foreground=MUTED).pack(side='right')
        ttk.Label(outer,text='GPU power budget  •  acoustic feedback  •  Apple automatic cooling',foreground=MUTED).pack(anchor='w',pady=(0,12))
        tiles=ttk.Frame(outer);tiles.pack(fill='x'); self.tiles={}
        for i,(k,label) in enumerate([('fans','FANS · RPM'),('cap','GPU CAP · W'),('power','GPU DRAW · W'),('load','GPU ACTIVE'),('temp','CPU / GPU · °C')]):
            f=tk.Frame(tiles,bg=PANEL,padx=12,pady=10);f.grid(row=0,column=i,sticky='nsew',padx=(0,6));tiles.columnconfigure(i,weight=1);tk.Label(f,text=label,bg=PANEL,fg=MUTED,font=('Helvetica',10)).pack(anchor='w');v=tk.Label(f,text='—',bg=PANEL,fg=FG,font=('Helvetica',20,'bold'));v.pack(anchor='w');self.tiles[k]=v
        self.status=tk.StringVar(value='Monitor only · no changes made'); ttk.Label(outer,textvariable=self.status,foreground=GREEN,font=('Helvetica',12,'bold'),wraplength=1050).pack(anchor='w',pady=10)
        graph=ttk.Frame(outer);graph.pack(fill='both',expand=True); gh=ttk.Frame(graph);gh.pack(fill='x');ttk.Label(gh,text='Live history',font=('Helvetica',15,'bold')).pack(side='left');self.window=tk.StringVar(value='30 min'); ttk.Combobox(gh,textvariable=self.window,values=['5 min','15 min','30 min','60 min'],state='readonly',width=9).pack(side='right');self.window.trace_add('write',lambda *_:self.draw_both())
        self.canvas=tk.Canvas(graph,bg=PANEL,highlightthickness=0,height=190);self.canvas.pack(fill='both',expand=True,pady=6);self.canvas.bind('<Configure>',lambda _:self.draw())
        legend=ttk.Frame(graph);legend.pack(fill='x')
        for name,c in [('Fan 1',BLUE),('Fan 2',PURPLE),('Verified GPU cap',ORANGE),('Measured GPU draw',GREEN),('RPM target',MUTED)]: ttk.Label(legend,text='━ '+name,foreground=c).pack(side='left',padx=(0,15))
        self.lm=LMPanel(outer,self,demo)
        controls=ttk.Frame(outer);controls.pack(fill='x',pady=(12,0)); controls.columnconfigure(0,weight=1);controls.columnconfigure(1,weight=1)
        manual=ttk.Frame(controls,padding=(0,0,15,0));manual.grid(row=0,column=0,sticky='nsew');ttk.Label(manual,text='Manual power limit',font=('Helvetica',15,'bold')).grid(row=0,column=0,columnspan=3,sticky='w')
        self.manual=tk.StringVar(value=str(min(20,agent.original)));ttk.Label(manual,text='Requested watts').grid(row=1,column=0,sticky='w');ttk.Entry(manual,textvariable=self.manual,width=8).grid(row=1,column=1,padx=6,pady=5);ttk.Button(manual,text='Apply manual',command=self.apply).grid(row=1,column=2)
        ttk.Button(manual,text='Restore original / stop',command=self.restore).grid(row=2,column=0,columnspan=3,sticky='ew',pady=4);ttk.Label(manual,text=f'Session baseline: {agent.original:g} W (* no custom cap)',foreground=MUTED).grid(row=3,column=0,columnspan=3,sticky='w');ttk.Button(manual,text='Export history CSV',command=self.export).grid(row=4,column=0,columnspan=3,sticky='ew',pady=4)
        auto=ttk.Frame(controls);auto.grid(row=0,column=1,sticky='nsew');ttk.Label(auto,text='Adaptive quiet mode',font=('Helvetica',15,'bold')).grid(row=0,column=0,columnspan=4,sticky='w');self.fields={}
        specs=[('target','Target RPM',2500),('band','Deadband ± RPM',250),('minimum','Min W',min(8,agent.original)),('maximum','Max W',min(40,agent.original)),('warmup','Active warm-up s',120),('settle','Settle time s',90),('up','Increase W',1),('down','Decrease W',2)]
        for i,(key,label,val) in enumerate(specs):
            r=1+i//2;c=(i%2)*2;ttk.Label(auto,text=label).grid(row=r,column=c,sticky='w',padx=(0,5),pady=3);v=tk.StringVar(value=str(val));self.fields[key]=v;ttk.Entry(auto,textvariable=v,width=7).grid(row=r,column=c+1,sticky='w',padx=(0,10))
        ttk.Button(auto,text='Start / restart adaptive',command=self.auto).grid(row=5,column=0,columnspan=2,sticky='ew',pady=5);ttk.Button(auto,text='Pause · hold cap',command=self.pause).grid(row=5,column=2,columnspan=2,sticky='ew',pady=5)
        ttk.Label(outer,text='Adaptive changes only with valid telemetry. Temperature guards use CPU/GPU averages; fan control is never modified.',foreground=MUTED,wraplength=1000).pack(anchor='w',pady=(5,0))
        root.protocol('WM_DELETE_WINDOW',self.close);root.after(200,self.tick)
    def write(self,watts):
        if self.failed: raise RuntimeError('GPU helper failed; restart after recovery')
        if self.external: raise RuntimeError('GPU cap changed externally; restore or restart before controlling again')
        n=round(watts*1000)
        if not 1000<=n<=round(self.agent.original*1000): raise ValueError('Limit must be between 1 W and the session baseline')
        try: result=self.agent.command('SET '+str(n))
        except Exception: self.failed=True;self.mode='Fault';self.ctrl=None;raise
        if abs(result-n/1000)>.0005: raise RuntimeError('Unexpected GPU readback')
        self.custom=True;return result
    def apply(self):
        try:
            self.write(float(self.manual.get())); self.mode='Manual'; self.ctrl=None;self.status.set('Manual · verified cap applied')
        except Exception as e: self.status.set(str(e));messagebox.showerror('Cannot apply',str(e))
    def auto(self):
        try:
            s=Settings(**{k:float(v.get()) for k,v in self.fields.items()}).validate()
            if s.maximum>self.agent.original: raise ValueError('Maximum exceeds original GPU cap')
            if self.last_valid is None or time.monotonic()-self.last_valid>6: raise ValueError('Wait for valid fan and GPU telemetry')
            initial=max(s.minimum,min(s.maximum,self.agent.cap if self.custom else float(self.manual.get())))
            self.write(initial);self.ctrl=Controller(s,time.monotonic());self.mode='Adaptive';self.status.set('Adaptive · warming up')
        except Exception as e: self.status.set(str(e));messagebox.showerror('Cannot start adaptive',str(e))
    def pause(self):
        if not self.failed: self.mode='Manual' if self.custom else 'Monitor';self.ctrl=None;self.status.set('Paused · cap held' if self.custom else 'Monitor only')
    def restore(self):
        self.ctrl=None
        try:
            if self.failed: raise RuntimeError('Helper unavailable. Quit and run Recover.command.')
            result=self.agent.command('RESTORE')
            if abs(result-self.agent.original)>.0005: raise RuntimeError('Original cap not verified; restart / check recovery')
            self.mode='Monitor';self.custom=False;self.external=False;self.status.set('Original GPU cap restored · monitor only')
        except Exception as e: self.failed=True;self.mode='Fault';self.status.set(str(e));messagebox.showerror('Restore failed',str(e))
    def demo_sample(self,now):
        elapsed=now-self.start;active=.85 if int(elapsed//50)%3!=1 else .03;power=min(self.agent.cap,38) if active>.2 else .5
        desired=max(0,(power-8)*125); self.demo_rpm+=(desired-self.demo_rpm)*.045; self.demo_temp+=(43+power*.95-self.demo_temp)*.06
        return now,([self.demo_rpm,self.demo_rpm*.92],Sample(self.demo_rpm,power,active,self.demo_temp,self.demo_temp-4))
    def tick(self):
        if self.closed:return
        now=time.monotonic();item=self.demo_sample(now) if self.demo else self.telemetry.latest()
        try:
            if not self.failed and now-self.last_get>=3:
                before=self.agent.cap;cap=self.agent.command('GET');self.last_get=now
                if abs(cap-before)>.0005:
                    self.ctrl=None;self.external=True;self.mode='Monitor';self.status.set('GPU cap changed externally · adaptive stopped; restore or restart before controlling again')
            if item:
                stamp,(fans,sample)=item
                if now-stamp<=6:
                    self.last_valid=stamp;self.last_sample=sample
                    if self.ctrl and not self.failed:
                        new,why=self.ctrl.step(now,self.agent.cap,sample)
                        if new is not None:self.write(new)
                        self.status.set('Adaptive · '+why)
                    self.tiles['fans'].config(text=f'{fans[0]:.0f} / {fans[1]:.0f}');self.tiles['power'].config(text=f'{sample.power:.1f}');self.tiles['load'].config(text=f'{sample.active:.0%}');self.tiles['temp'].config(text=f'{sample.cpu_temp:.0f} / {sample.gpu_temp:.0f}')
                    self.hist.append((time.time(),now,*fans,self.agent.cap if self.custom and not self.failed and not self.external else None,sample.power,sample.active,sample.cpu_temp,sample.gpu_temp,self.mode,self.ctrl.s.target if self.ctrl else None));self.draw()
            if self.last_valid is None or now-self.last_valid>6:
                if self.ctrl:self.ctrl=None;self.mode='Manual';self.status.set('Telemetry stale · adaptive stopped; last cap held. Restart adaptive after recovery.')
                elif not self.failed and self.mode=='Monitor':self.status.set('Waiting for telemetry'+(' · '+str(self.telemetry.error) if self.telemetry and self.telemetry.error else ''))
                for key in ('fans','power','load','temp'):self.tiles[key].config(text='—')
            self.tiles['cap'].config(text='—' if self.failed else f'{self.agent.cap:g}'+('' if self.custom and not self.external else ' *'))
        except Exception as e:
            self.ctrl=None;self.failed=True;self.mode='Fault';self.status.set('Controller stopped · '+str(e)+' · quit and recover');self.agent.close()
        try:
            self.lm.tick(now)
        except Exception:
            # Optional diagnostics must never interrupt the thermal controller.
            self.lm.close();self.lm.enabled=False;self.lm.status.set('LM diagnostics stopped after an error; GPU controller unaffected');self.lm.toggle.config(text='Connect LM Studio' if not self.demo else 'Resume simulation')
        self.root.after(1000 if self.demo else 500,self.tick)
    def chart_bounds(self):
        end=time.monotonic();duration=int(self.window.get().split()[0])*60;start=max(self.start,end-duration);return start,max(end,start+60)
    def draw_both(self):
        self.draw()
        if hasattr(self,'lm'):self.lm.draw()
    def draw(self):
        c=self.canvas;c.delete('all');w=c.winfo_width();h=c.winfo_height()
        if w<100 or h<90:return
        l,r,t,b=62,w-62,22,h-35;start,end=self.chart_bounds();rows=[p for p in self.hist if p[1]>=start]
        rpmmax=max(4000,math.ceil(max([p[2] for p in rows]+[p[3] for p in rows]+[p[10] or 0 for p in rows]+[0])/1000)*1000);wmax=max(40,math.ceil(max([p[4] or 0 for p in rows]+[p[5] for p in rows]+[0])/10)*10)
        x=lambda ts:l+(ts-start)/(end-start)*(r-l);y=lambda value,scale:b-value/scale*(b-t)
        c.create_text(l,t-11,text='RPM',anchor='w',fill=BLUE);c.create_text(r,t-11,text='Watts',anchor='e',fill=ORANGE)
        for j in range(5):
            f=j/4;yy=b-f*(b-t);c.create_line(l,yy,r,yy,fill=GRID);c.create_text(l-8,yy,text=f'{rpmmax*f:.0f}',anchor='e',fill=MUTED);c.create_text(r+8,yy,text=f'{wmax*f:g}',anchor='w',fill=MUTED)
            xx=l+f*(r-l);c.create_line(xx,t,xx,b,fill=GRID);c.create_text(xx,b+13,text=time.strftime('%H:%M:%S',time.localtime(time.time()-(time.monotonic()-(start+f*(end-start))))),fill=MUTED)
        for idx,color,scale,dash in [(2,BLUE,rpmmax,None),(3,PURPLE,rpmmax,None),(4,ORANGE,wmax,None),(5,GREEN,wmax,None),(10,MUTED,rpmmax,(5,4))]:
            points=[];prev=None
            def flush():
                if len(points)>=4:c.create_line(*points,fill=color,width=2,dash=dash or ())
                elif len(points)==2:c.create_oval(points[0]-2,points[1]-2,points[0]+2,points[1]+2,fill=color,outline='')
            for p in rows:
                if p[idx] is None or (prev is not None and p[1]-prev>6):flush();points=[]
                if p[idx] is not None:
                    xx=x(p[1]);yy=y(p[idx],scale)
                    if idx in (4,10) and points:points.extend([xx,points[-1]])
                    points.extend([xx,yy])
                prev=p[1]
            flush()
        if not rows:c.create_text((l+r)/2,(t+b)/2,text='Waiting for sensor samples…',fill=MUTED)
    def export(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='quiet-inference.csv',filetypes=[('CSV','*.csv')]);
        if not path:return
        with open(path,'w',newline='') as f:
            writer=csv.writer(f);writer.writerow(['timestamp_local','elapsed_s','fan_1_rpm','fan_2_rpm','verified_custom_cap_w','gpu_draw_w','gpu_active_ratio','cpu_avg_c','gpu_avg_c','mode','target_rpm'])
            for p in self.hist:writer.writerow([time.strftime('%Y-%m-%dT%H:%M:%S%z',time.localtime(p[0])),round(p[1]-self.start,2),*p[2:]])
    def close(self):
        if self.closed:return
        self.closed=True
        self.lm.close()
        try:
            if not self.failed:
                result=self.agent.command('QUIT')
                if self.custom and abs(result-self.agent.original)>.0005:raise RuntimeError('Original cap not verified')
        except Exception as e:messagebox.showwarning('Check recovery','Could not verify restoration. Run Recover.command. '+str(e))
        finally:
            self.agent.close()
            if self.telemetry:self.telemetry.close()
            self.root.destroy()

def main():
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');args=p.parse_args()
    root=tk.Tk();root.withdraw();agent=None;telemetry=None
    try:
        if args.demo:agent=DemoAgent()
        else:
            if sys.platform!='darwin' or os.uname().machine!='arm64' or os.geteuid()==0:raise RuntimeError('Run as a normal user on Apple Silicon using Launch.command')
            path=shutil.which('macmon');
            if not path:raise RuntimeError('macmon not found; run Setup.command')
            agent=Agent();telemetry=Telemetry(path)
        app=App(root,agent,telemetry,args.demo);root.deiconify()
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,lambda *_:root.after(0,app.close))
        root.mainloop()
    except Exception as e:messagebox.showerror('QuietInference',str(e));raise
    finally:
        if telemetry:telemetry.close()
        if agent:agent.close()
if __name__=='__main__':main()
