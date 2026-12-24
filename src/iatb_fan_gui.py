#!/usr/bin/env python3
"""IATB-FanControl GUI — Tkinter/stdlib, read-only simulation."""
from __future__ import annotations
import importlib.util
import json
import math
import os
import shutil
import sqlite3
import sys
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from datetime import datetime

HOME = Path.home()
CONFIG = HOME / ".config" / "iatb-fan"
CURVE = CONFIG / "curve.json"
RULES = CONFIG / "rules.json"
REPORTS = HOME / "Documents" / "Rapport" / "IA-FanControl"
CORE_PATH = HOME / ".local" / "lib" / "iatb-fan" / "iatb_fan.py"
SPEC = importlib.util.spec_from_file_location("iatb_fan_core", CORE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Moteur iatb-fan introuvable. Lancez bash install.sh.")
CORE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CORE
SPEC.loader.exec_module(CORE)

BG = "#030a12"
PANEL = "#061522"
PANEL2 = "#0a2033"
LINE = "#15506b"
TEXT = "#e7f7ff"
MUTED = "#9bb9cb"
CYAN = "#20d9ff"
BLUE = "#087cff"
GREEN = "#43ff79"
ORANGE = "#ffb43b"
RED = "#ff344d"
FONT = ("DejaVu Sans", 10)
MONO = ("DejaVu Sans Mono", 10)

class Gauge(tk.Canvas):
    def __init__(self, master, kind, **kwargs):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground=LINE, **kwargs)
        self.kind = kind
        self.value = 0
        self.actual = None
        self.configure(width=320, height=245)
        self.bind("<Configure>", lambda _e: self.draw())

    def set_value(self, value, actual=None):
        self.value = value if value is not None else 0
        self.actual = actual
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = max(120, self.winfo_width()), max(140, self.winfo_height())
        cx, cy = w / 2, h * .56
        r = min(w * .38, h * .38)
        if self.kind == "rpm":
            self.create_text(18, 15, anchor="nw", text="TACHYMÈTRE / RPM", fill=CYAN, font=("DejaVu Sans", 10, "bold"))
            start, extent = 135, 270
            for i in range(71):
                val = i * 100
                angle = math.radians(start - (val / 7000) * extent)
                major = val % 1000 == 0 or val in (2000, 6200, 7000)
                inner = r * (.77 if major else .84)
                outer = r * .98
                x1, y1 = cx + inner * math.cos(angle), cy - inner * math.sin(angle)
                x2, y2 = cx + outer * math.cos(angle), cy - outer * math.sin(angle)
                color = RED if val >= 6200 else GREEN if val >= 2000 else BLUE
                self.create_line(x1, y1, x2, y2, fill=color if major else LINE, width=2 if major else 1)
                if major:
                    tx, ty = cx + r * .64 * math.cos(angle), cy - r * .64 * math.sin(angle)
                    self.create_text(tx, ty, text=str(val), fill=TEXT if val in (2000,6200,7000) else MUTED, font=("DejaVu Sans", max(7, int(min(w,h)/42))))
            val = max(0, min(7000, float(self.value)))
            # Segmented luminous arc follows the simulated RPM value (no classic needle).
            for led in range(101):
                led_value = led * 70
                angle = math.radians(180 - (led_value / 7000) * 180)
                rr = r * .89
                lx, ly = cx + rr * math.cos(angle), cy - rr * math.sin(angle)
                active = led_value <= val
                color = RED if led_value >= 6200 else ORANGE if led_value >= 5000 else GREEN if led_value >= 2000 else BLUE
                radius = max(1.3, min(w,h) / 170) if active else max(0.7, min(w,h) / 260)
                self.create_oval(lx-radius,ly-radius,lx+radius,ly+radius,fill=color if active else "#16384d",outline="")
            self.create_text(cx, cy + r*.19, text=f"{int(val):,}".replace(",", " "), fill=TEXT, font=("DejaVu Sans", max(18, int(min(w,h)/10)), "bold"))
            self.create_text(cx, cy + r*.42, text="RPM", fill=CYAN, font=("DejaVu Sans", max(12, int(min(w,h)/19)), "bold"))
            self.create_text(cx, cy + r*.58, text="RPM SIMULÉS", fill=MUTED, font=FONT)
            self.create_text(18, h-18, anchor="sw", text=f"RPM mesurés (lecture) : {self.actual if self.actual is not None else 'N/D'} RPM", fill=MUTED, font=FONT)
        else:
            self.create_text(18, 15, anchor="nw", text="TEMPÉRATURE CPU", fill=CYAN, font=("DejaVu Sans", 10, "bold"))
            top, bottom = 48, h - 28
            x = w * .28
            y = lambda t: bottom - (max(0, min(120, t)) / 120) * (bottom-top)
            self.create_rectangle(x-12, top, x+12, bottom, fill="#07101a", outline=LINE, width=2)
            zones = [(0,40,BLUE),(40,60,GREEN),(60,85,ORANGE),(85,120,RED)]
            for a,b,color in zones:
                self.create_rectangle(x-9,y(b),x+9,y(a),fill=color,outline="")
            self.create_rectangle(x-14,y(100),x+14,y(100),outline=TEXT,width=2)
            self.create_text(x+25,y(100),anchor="w",text="⚠ 100°",fill=RED,font=("DejaVu Sans",9,"bold"))
            for t in range(0,121,10):
                yy=y(t); major=t%20==0 or t in (40,60,85,100,120)
                self.create_line(x+14,yy,x+(27 if major else 20),yy,fill=TEXT if major else LINE,width=2 if major else 1)
                if major:
                    self.create_text(x+33,yy,text=str(t),anchor="w",fill=MUTED,font=("DejaVu Sans",8))
            temp=max(0,min(120,float(self.value)))
            yy=y(temp)
            self.create_line(x-22,yy,x+22,yy,fill=TEXT,width=3)
            self.create_text(w*.70, h*.46, text=f"{temp:.1f}°", fill=RED if temp>=85 else ORANGE if temp>=60 else GREEN if temp>=40 else CYAN, font=("DejaVu Sans", max(18,int(min(w,h)/9)), "bold"))
            self.create_text(w*.70, h*.62, text="CPU", fill=MUTED, font=FONT)
            self.create_text(18,h-18,anchor="sw",text="Alerte visuelle dès 100 °C",fill=RED,font=("DejaVu Sans",8))

class LoadBar(tk.Canvas):
    def __init__(self, master, **kwargs):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground=LINE, height=100, **kwargs)
        self.value=0
        self.bind("<Configure>",lambda _e:self.draw())
    def set_value(self,value):
        # CPU utilization is physically bounded at 100%; the extension is reserved for frequency boost metadata.
        self.value=max(0,min(100,float(value or 0))); self.draw()
    def draw(self):
        self.delete("all"); w=max(100,self.winfo_width()); h=max(70,self.winfo_height())
        self.create_text(18,14,anchor="nw",text="CHARGE CPU",fill=CYAN,font=("DejaVu Sans",10,"bold"))
        left,right=18,w-18; y=h*.53; height=max(14,h*.22); span=right-left
        self.create_rectangle(left,y-height/2,right,y+height/2,fill="#07101a",outline=LINE)
        for a,b,color in [(0,50,BLUE),(50,80,GREEN),(80,100,RED)]:
            x1=left+span*a/120; x2=left+span*b/120
            self.create_rectangle(x1,y-height/2,x2,y+height/2,fill=color,outline="")
        # Hatched visual extension is explicitly not CPU load: boost frequency data is not yet available.
        x100=left+span*100/120
        self.create_rectangle(x100,y-height/2,right,y+height/2,fill="#25101b",outline=RED,width=1)
        for xx in range(int(x100-10),int(right+height),12):
            self.create_line(xx,y+height/2,xx+height, y-height/2,fill="#8d293a",width=2)
        self.create_rectangle(left,y-height/2,right,y+height/2,outline=LINE)
        for pct in range(0,101,10):
            x=left+span*pct/120
            self.create_line(x,y+height/2+2,x,y+height/2+8,fill=TEXT if pct%20==0 else MUTED)
            self.create_text(x,y+height/2+18,text=str(pct),fill=MUTED,font=("DejaVu Sans",8))
        # Turbo is shown as a distinct extension from 100% to 120%.
        x100=left+span*100/120
        self.create_text(x100,y-height/2-9,text="MAX",anchor="s",fill=RED,font=("DejaVu Sans",8,"bold"))
        self.create_text(right,y-height/2-9,text="BOOST FRÉQUENCE : N/D",anchor="se",fill=ORANGE,font=("DejaVu Sans",8,"bold"))
        marker=left+span*self.value/120
        self.create_line(marker,y-height/2-7,marker,y+height/2+8,fill=TEXT,width=2)
        self.create_text(right,14,anchor="ne",text=f"{self.value:.1f} %",fill=TEXT,font=("DejaVu Sans",13,"bold"))

class FanControlGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("IATB-FanControl 0.5.0  |  THERMAL MONITOR")
        self.configure(bg=BG)
        sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
        # Dashboard composition follows the approved wide instrument-panel reference.
        width=max(1000,int(sw*.96)); height=max(680,int(sh*.90))
        width=min(width,sw); height=min(height,sh)
        self.geometry(f"{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2)}")
        self.minsize(1000,680)
        self.protocol("WM_DELETE_WINDOW",self.destroy)
        self.engine=CORE.load_rule_engine()
        self.data={}
        self.current_page="LIVE"
        self._build()
        self.refresh()

    def _build(self):
        style=ttk.Style(self); style.theme_use("clam")
        style.configure("TFrame",background=BG); style.configure("TLabel",background=BG,foreground=TEXT,font=FONT)
        style.configure("TButton",background="#0a2033",foreground=TEXT,padding=(12,9),font=("DejaVu Sans",10,"bold"),borderwidth=1,relief="raised")
        style.map("TButton",background=[("active","#0c4665")],foreground=[("active","#ffffff")])
        style.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=TEXT)
        header=tk.Frame(self,bg="#050e19",height=76,highlightbackground=CYAN,highlightthickness=1); header.pack(fill="x")
        tk.Label(header,text="◢",bg="#050e19",fg=RED,font=("DejaVu Sans",20,"bold")).pack(side="left",padx=(14,4),pady=12)
        tk.Label(header,text="IATB",bg="#050e19",fg=TEXT,font=("DejaVu Sans",24,"italic","bold")).pack(side="left",padx=(6,8),pady=8)
        tk.Label(header,text="FANCONTROL\nMONITORING THERMIQUE  /  MacBookPro8,1",justify="left",bg="#050e19",fg=MUTED,font=("DejaVu Sans",10,"bold")).pack(side="left",padx=10,pady=8)
        self.status_label=tk.Label(header,text="●  SIMULATION / LECTURE SEULE",bg="#062014",fg=GREEN,font=("DejaVu Sans",10,"bold"),padx=14,pady=8,highlightbackground=GREEN,highlightthickness=1); self.status_label.pack(side="right",padx=18,pady=12)
        nav=tk.Frame(self,bg=BG); nav.pack(fill="x",padx=12,pady=(8,4))
        for label,page in [("LIVE","LIVE"),("HISTORIQUE DB","DB"),("RÈGLES","RULES"),("RÉGLAGES","SETTINGS")]:
            ttk.Button(nav,text=label,command=lambda p=page:self.show_page(p)).pack(side="left",padx=(0,6))
        self.content=tk.Frame(self,bg=BG); self.content.pack(fill="both",expand=True,padx=12,pady=4)
        self.live=tk.Frame(self.content,bg=BG); self.live.pack(fill="both",expand=True)
        self.live.grid_columnconfigure(0,weight=2,uniform="gauges")
        self.live.grid_columnconfigure(1,weight=1,uniform="gauges")
        self.live.grid_columnconfigure(2,weight=2,uniform="gauges")
        self.live.grid_rowconfigure(0,weight=5); self.live.grid_rowconfigure(1,weight=1)
        self.rpm=Gauge(self.live,"rpm"); self.rpm.grid(row=0,column=0,sticky="nsew",padx=5,pady=5)
        self.temp=Gauge(self.live,"temp"); self.temp.grid(row=0,column=1,sticky="nsew",padx=5,pady=5)
        self.load=LoadBar(self.live); self.load.grid(row=0,column=2,sticky="nsew",padx=5,pady=5)
        self.metrics=tk.Frame(self.live,bg="#040e19",highlightbackground=CYAN,highlightthickness=1); self.metrics.grid(row=1,column=0,columnspan=3,sticky="nsew",padx=5,pady=5)
        self.metric_labels={}
        for i,(key,label) in enumerate([("action","RÈGLE ACTIVE"),("segment","SEGMENT"),("mbpfan","MBPFAN"),("history","HISTORIQUE")]):
            box=tk.Frame(self.metrics,bg=PANEL); box.grid(row=0,column=i,sticky="nsew",padx=8,pady=8)
            self.metrics.grid_columnconfigure(i,weight=1)
            tk.Label(box,text=label,bg=PANEL,fg=MUTED,font=("DejaVu Sans",8,"bold")).pack(anchor="w")
            v=tk.Label(box,text="—",bg=PANEL,fg=CYAN,font=("DejaVu Sans",10,"bold"),wraplength=180); v.pack(anchor="w")
            self.metric_labels[key]=v
        self.bottom=tk.Frame(self,bg="#050e19",highlightbackground=CYAN,highlightthickness=1); self.bottom.pack(fill="x",side="bottom",padx=8,pady=4)
        tk.Label(self.bottom,text="PROFIL COURBE",bg="#091827",fg=MUTED,font=("DejaVu Sans",8,"bold")).pack(side="left",padx=(14,6),pady=10)
        self.profile=ttk.Combobox(self.bottom,state="readonly",values=("LINEAR — 4 références","STEP — paliers"),width=23)
        self.profile.pack(side="left",padx=4,pady=6)
        self.profile.set("LINEAR — 4 références" if CORE.load_json(CURVE).get("interpolation","linear")=="linear" else "STEP — paliers")
        ttk.Button(self.bottom,text="APPLIQUER",command=self.apply_profile).pack(side="left",padx=5)
        ttk.Button(self.bottom,text="Charger JSON…",command=self.load_custom_curve).pack(side="left",padx=5)
        ttk.Button(self.bottom,text="Règles JSON…",command=self.load_custom_rules).pack(side="left",padx=5)
        self.footer=tk.Label(self,bg="#030a12",fg=MUTED,text="ⓘ  Aucune écriture sur le matériel. mbpfan reste actif  •  Rafraîchissement ~1 s",font=("DejaVu Sans",9),anchor="w",padx=14)
        self.footer.pack(fill="x",side="bottom",pady=(0,4))

    def show_page(self,page):
        self.current_page=page
        if page=="LIVE":
            self._clear_extra(); self.live.pack(fill="both",expand=True); return
        self.live.pack_forget(); self._clear_extra()
        frame=tk.Frame(self.content,bg=PANEL); frame.pack(fill="both",expand=True)
        if page=="DB":
            tk.Label(frame,text="HISTORIQUE JOURNALIER SQLITE",bg=PANEL,fg=CYAN,font=("DejaVu Sans",12,"bold")).pack(anchor="w",padx=18,pady=12)
            REPORTS.mkdir(parents=True,exist_ok=True)
            listing=tk.Listbox(frame,bg="#06101b",fg=TEXT,selectbackground="#15506e",font=MONO,relief="flat")
            listing.pack(fill="both",expand=True,padx=18,pady=8)
            files=sorted(list(REPORTS.glob("*.db"))+list(REPORTS.glob("*.db.gz")),reverse=True)
            for path in files: listing.insert("end",f"{path.name}    {path.stat().st_size/1024:.1f} KiB")
            controls=tk.Frame(frame,bg=PANEL); controls.pack(fill="x",padx=18,pady=10)
            ttk.Button(controls,text="Ouvrir dossier",command=lambda:CORE.subprocess.Popen(["xdg-open",str(REPORTS)])).pack(side="left",padx=4)
            ttk.Button(controls,text="Actualiser",command=lambda:self.show_page("DB")).pack(side="left",padx=4)
            ttk.Button(controls,text="Exporter DB…",command=lambda:self.export_db(listing,files)).pack(side="left",padx=4)
        elif page=="RULES":
            tk.Label(frame,text="RÈGLES ACTIVES — PRIORITÉ",bg=PANEL,fg=CYAN,font=("DejaVu Sans",12,"bold")).pack(anchor="w",padx=18,pady=12)
            text=tk.Text(frame,bg="#06101b",fg=TEXT,insertbackground=TEXT,relief="flat",font=MONO,wrap="word")
            text.pack(fill="both",expand=True,padx=18,pady=8)
            text.insert("1.0",json.dumps(CORE.load_json(RULES),ensure_ascii=False,indent=2)+"\n\nTHERMAL_MAX > THERMAL_GUARD > POWERFUL > LOW_IDLE > CURVE")
            text.configure(state="disabled")
        elif page=="SETTINGS":
            tk.Label(frame,text="RÉGLAGES & CONFIGURATION",bg=PANEL,fg=CYAN,font=("DejaVu Sans",12,"bold")).pack(anchor="w",padx=18,pady=12)
            for label,path in [("Courbe active",CURVE),("Règles actives",RULES),("Dossier des rapports",REPORTS)]:
                row=tk.Frame(frame,bg=PANEL); row.pack(fill="x",padx=18,pady=8)
                tk.Label(row,text=label,width=20,anchor="w",bg=PANEL,fg=MUTED).pack(side="left")
                tk.Label(row,text=str(path),bg=PANEL,fg=TEXT).pack(side="left",fill="x",expand=True)
            tk.Label(frame,text="La collecte est enregistrée quand LIVE est actif. Les anciennes bases sont compressées en .db.gz.",bg=PANEL,fg=MUTED,wraplength=700).pack(anchor="w",padx=18,pady=14)

    def _clear_extra(self):
        for widget in self.content.winfo_children():
            if widget is not self.live: widget.destroy()

    def apply_profile(self):
        name=self.profile.get()
        source=CONFIG/"profiles"/("curve-linear.json" if name.startswith("LINEAR") else "curve-step.json")
        if not source.exists():
            messagebox.showerror("Profil absent",f"Fichier de profil introuvable : {source}"); return
        try:
            curve=CORE.load_json(source); CORE.validate_curve(curve)
            backup=CURVE.with_name("curve.json.backup-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            if CURVE.exists(): shutil.copy2(CURVE,backup)
            shutil.copy2(source,CURVE)
            self.engine=CORE.load_rule_engine()
            messagebox.showinfo("Profil appliqué",f"{curve.get('name')}\nSauvegarde précédente : {backup.name if backup.exists() else 'aucune'}\nSimulation uniquement.")
            self.refresh()
        except Exception as exc: messagebox.showerror("Erreur de profil",str(exc))

    def load_custom_curve(self):
        path=filedialog.askopenfilename(title="Choisir une courbe JSON",filetypes=[("Configuration JSON","*.json"),("Tous les fichiers","*")])
        if not path:return
        try:
            curve=CORE.load_json(Path(path)); CORE.validate_curve(curve)
            backup=CURVE.with_name("curve.json.backup-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(CURVE,backup); shutil.copy2(path,CURVE)
            self.profile.set("LINEAR — 4 références" if curve.get("interpolation","linear")=="linear" else "STEP — paliers")
            self.refresh(); messagebox.showinfo("Courbe chargée",f"Configuration validée. Sauvegarde : {backup.name}")
        except Exception as exc:messagebox.showerror("Courbe invalide",str(exc))

    def load_custom_rules(self):
        path=filedialog.askopenfilename(title="Choisir les règles JSON",filetypes=[("Configuration JSON","*.json"),("Tous les fichiers","*")])
        if not path:return
        try:
            rules=CORE.load_json(Path(path))
            if rules.get("mode")!="simulation" or rules.get("zero_rpm",{}).get("enabled",False):
                raise ValueError("Les règles doivent rester en simulation et ZERO RPM doit être désactivé.")
            backup=RULES.with_name("rules.json.backup-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(RULES,backup); shutil.copy2(path,RULES)
            self.engine=CORE.load_rule_engine(); self.refresh()
            messagebox.showinfo("Règles chargées",f"Règles validées. Sauvegarde : {backup.name}")
        except Exception as exc:messagebox.showerror("Règles invalides",str(exc))

    def export_db(self,listing,files):
        sel=listing.curselection()
        if not sel:return
        source=files[sel[0]]
        dest=filedialog.asksaveasfilename(initialfile=source.name,defaultextension=source.suffix)
        if dest:shutil.copy2(source,dest)

    def refresh(self):
        try:
            data=CORE.status_data(self.engine)
            CORE.record_snapshot(data)
            self.data=data
            fan=data.get("fan",{})
            self.rpm.set_value(data.get("target"),fan.get("rpm"))
            self.temp.set_value(data.get("temperature"))
            self.load.set_value(data.get("load"))
            for key,val in [("action",data.get("action","N/D")),("segment",data.get("segment","N/D")),("mbpfan",data.get("mbpfan","N/D")),("history",datetime.now().strftime("%Y-%m-%d"))]:
                self.metric_labels[key].configure(text=str(val))
            self.status_label.configure(text="● SIMULATION / LECTURE SEULE",fg=GREEN)
            errors=[data.get("curve_error"),data.get("rules_error")]
            if any(errors): self.status_label.configure(text="⚠ ERREUR CONFIGURATION",fg=ORANGE)
        except Exception as exc:
            self.status_label.configure(text="⚠ ERREUR CAPTEURS",fg=RED)
            self.footer.configure(text=str(exc))
        if self.winfo_exists(): self.after(1000,self.refresh)

if __name__=="__main__":
    FanControlGUI().mainloop()
