#!/usr/bin/env python3
"""IATB-FanControl GUI — supervision et bascule mbpfan/IATB."""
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

BG = "#02060d"
PANEL = "#071421"
PANEL2 = "#0b2031"
LINE = "#1b6480"
TEXT = "#e9f8ff"
MUTED = "#8caabc"
CYAN = "#25dcff"
BLUE = "#0787ff"
GREEN = "#45ff8a"
ORANGE = "#ffad32"
RED = "#ff3856"
VIOLET = "#9471ff"
GLASS = "#0a1a2a"
CARBON = "#0b1119"
FONT = ("DejaVu Sans", 10)
MONO = ("DejaVu Sans Mono", 10)

class Gauge(tk.Canvas):
    """Canvas instrument: luminous segmented RPM arc or vertical thermal column."""
    def __init__(self, master, kind, **kwargs):
        super().__init__(master, bg=PANEL, highlightthickness=1,
                         highlightbackground=LINE, **kwargs)
        self.kind = kind
        self.value = 0
        self.actual = None
        self.configure(width=420 if kind == "rpm" else 230, height=360)
        self.bind("<Configure>", lambda _e: self.draw())

    def set_value(self, value, actual=None):
        self.value = value if value is not None else 0
        self.actual = actual
        self.draw()

    def _label(self, x, y, text, color=TEXT, size=10, anchor="center", bold=False):
        self.create_text(x, y, text=text, fill=color, anchor=anchor,
                         font=("DejaVu Sans", size, "bold" if bold else "normal"))

    def draw(self):
        self.delete("all")
        w, h = max(180, self.winfo_width()), max(200, self.winfo_height())
        # Layered smoked-glass panel: deep gradient-like bands, carbon diagonals and scanlines.
        self.create_rectangle(1, 1, w-2, h-2, fill="#071523", outline="#0c2b40", width=1)
        for yy in range(5, h, 5):
            self.create_line(2, yy, w-2, yy, fill="#091a29", width=1)
        for xx in range(-h, w, 18):
            self.create_line(xx, 2, xx+h, h-2, fill="#0b2030", width=1)
        self.create_rectangle(4, 4, w-5, h-5, outline="#12384f", width=1, stipple="gray12")
        # Angular corner brackets, like a machined instrument housing.
        for x1,y1,x2,y2 in [(4,4,36,4),(4,4,4,28),(w-36,4,w-4,4),(w-4,4,w-4,28),
                            (4,h-28,4,h-4),(4,h-4,36,h-4),(w-36,h-4,w-4,h-4),(w-4,h-28,w-4,h-4)]:
            self.create_line(x1,y1,x2,y2,fill=CYAN,width=2)
        if self.kind == "rpm":
            self._label(18, 19, "◉  RÉGIME VENTILATEUR", CYAN, 11, "w", True)
            cx, cy = w * .50, h * .57
            r = min(w * .40, h * .43)
            # Deep circular instrument bezel and subtle concentric rings.
            self.create_oval(cx-r*1.08, cy-r*1.08, cx+r*1.08, cy+r*1.08,
                             outline="#102f46", width=3)
            self.create_oval(cx-r*.73, cy-r*.73, cx+r*.73, cy+r*.73,
                             outline="#10263a", width=2)
            start_angle, sweep = 210, 240
            val = max(0, min(7000, float(self.value or 0)))
            active_end = val / 7000 * 100
            for i in range(100):
                frac = i / 99
                angle = math.radians(start_angle - frac*sweep)
                rr1, rr2 = r*.86, r*.98
                x1,y1 = cx+rr1*math.cos(angle), cy-rr1*math.sin(angle)
                x2,y2 = cx+rr2*math.cos(angle), cy-rr2*math.sin(angle)
                color = RED if frac >= 6200/7000 else ORANGE if frac >= .72 else GREEN if frac >= 2000/7000 else BLUE
                lit = i <= active_end
                self.create_line(x1,y1,x2,y2,fill=color if lit else "#16384d",
                                 width=max(2, int(min(w,h)/145)) if lit else 1)
            # Small precision ticks, with only five carefully placed labels to avoid collisions.
            for rpm in range(0,7001,100):
                angle=math.radians(start_angle-(rpm/7000)*sweep)
                major = rpm in (0,2000,4000,6200,7000) or rpm % 1000 == 0
                ri,ro = r*(.76 if major else .81),r*(.85 if major else .84)
                self.create_line(cx+ri*math.cos(angle),cy-ri*math.sin(angle),
                                 cx+ro*math.cos(angle),cy-ro*math.sin(angle),
                                 fill=TEXT if major else "#20465c",width=2 if major else 1)
            label_specs = [
                (0, .90, "0", "center"),
                (2000, .91, "2 000\n(MINI)", "center"),
                (4000, .90, "4 000", "center"),
                (6200, .90, "6 200\n(MAX)", "center"),
                (7000, .91, "7 000", "center"),
            ]
            for rpm, radius, label, anchor in label_specs:
                a=math.radians(start_angle-(rpm/7000)*sweep)
                lx,ly=cx+r*radius*math.cos(a),cy-r*radius*math.sin(a)
                if rpm == 0: lx,ly=cx-r*.91,cy+r*.68
                elif rpm == 2000: lx,ly=cx-r*.72,cy-r*.62
                elif rpm == 4000: lx,ly=cx,cy-r*.98
                elif rpm == 6200: lx,ly=cx+r*.75,cy-r*.54
                elif rpm == 7000: lx,ly=cx+r*.75,cy+r*.72
                self._label(lx,ly,label,TEXT if rpm in (0,2000,6200,7000) else MUTED,
                            max(8,int(min(w,h)/35)),anchor, rpm in (2000,6200))
            # Current value is the centre of the instrument, not a needle.
            self._label(cx,cy-8,f"{int(val):,}".replace(",", " "),TEXT,
                        max(22,int(min(w,h)/9)), "center", True)
            self._label(cx,cy+min(52,h*.12),"RPM",CYAN,max(15,int(min(w,h)/18)),"center",True)
            self._label(cx,cy+min(82,h*.19),"RPM / CONSIGNE",MUTED,9,"center",True)
            band_y=h-29
            self.create_rectangle(18,band_y-13,w-18,band_y+11,fill="#071321",outline="#17415a",width=1)
            self._label(30,band_y,f"∿  RPM mesurés (lecture) : {self.actual if self.actual is not None else 'N/D'} RPM",
                        TEXT,9,"w")
        else:
            self._label(16, 19, "♨  TEMPÉRATURE CPU", CYAN, 11, "w", True)
            top,bottom=52,h-32
            bar_x=w*.38
            yy=lambda t: bottom-(max(0,min(120,t))/120)*(bottom-top)
            # Glowing column and colored thermal zones.
            self.create_rectangle(bar_x-15,top-5,bar_x+15,bottom+5,fill="#04101a",outline="#14506a",width=2)
            for a,b,color in [(0,40,BLUE),(40,60,GREEN),(60,85,ORANGE),(85,120,RED)]:
                self.create_rectangle(bar_x-10,yy(b),bar_x+10,yy(a),fill=color,outline="")
            for t in range(0,121,10):
                y=yy(t); major=t in (0,40,60,85,100,120) or t%20==0
                self.create_line(bar_x+17,y,bar_x+(31 if major else 23),y,
                                 fill=TEXT if major else "#23516a",width=2 if major else 1)
                if major:
                    self._label(bar_x+37,y,f"{t} °C",TEXT if t!=100 else RED,
                                max(8,int(min(w,h)/35)),"w",t==100)
            temp=max(0,min(120,float(self.value or 0)))
            y=yy(temp)
            self.create_line(bar_x-24,y,bar_x+24,y,fill="#f3fbff",width=3)
            self.create_oval(bar_x-5,y-5,bar_x+5,y+5,fill=TEXT,outline=CYAN,width=1)
            color=RED if temp>=85 else ORANGE if temp>=60 else GREEN if temp>=40 else CYAN
            tx=w*.73
            self._label(tx,h*.48,f"{temp:.1f}°",color,max(19,int(min(w,h)/9)),"center",True)
            self._label(tx,h*.57,"Celsius",TEXT,10,"center")
            self._label(tx,h*.68,"CPU",MUTED,9,"center")
            if temp>=100:
                self._label(w*.72,yy(100),"⚠",RED,18,"center",True)
            self._label(14,h-15,"ALERTE VISUELLE DÈS 100 °C",RED,8,"w")


class LoadBar(tk.Canvas):
    """CPU load gauge with honest 0-100% utilization and a separate unknown boost zone."""
    def __init__(self, master, **kwargs):
        super().__init__(master, bg=PANEL, highlightthickness=1,
                         highlightbackground=LINE, height=360, **kwargs)
        self.value=0
        self.bind("<Configure>",lambda _e:self.draw())

    def set_value(self,value):
        self.value=max(0,min(100,float(value or 0)))
        self.draw()

    def draw(self):
        self.delete("all")
        w=max(240,self.winfo_width()); h=max(200,self.winfo_height())
        self.create_rectangle(1,1,w-2,h-2,fill="#071523",outline="#0c2b40",width=1)
        for yy in range(5,h,5): self.create_line(2,yy,w-2,yy,fill="#091a29")
        for xx in range(-h,w,18): self.create_line(xx,2,xx+h,h-2,fill="#0b2030")
        self.create_rectangle(4,4,w-5,h-5,outline="#12384f",width=1,stipple="gray12")
        for x1,y1,x2,y2 in [(4,4,34,4),(4,4,4,27),(w-34,4,w-4,4),(w-4,4,w-4,27),
                            (4,h-27,4,h-4),(4,h-4,34,h-4),(w-34,h-4,w-4,h-4),(w-4,h-27,w-4,h-4)]:
            self.create_line(x1,y1,x2,y2,fill=CYAN,width=2)
        self.create_text(18,19,anchor="nw",text="▦  CHARGE CPU",fill=CYAN,
                         font=("DejaVu Sans",11,"bold"))
        self.create_text(w-18,19,anchor="ne",text=f"{self.value:.0f} %",
                         fill=TEXT,font=("DejaVu Sans",15,"bold"))
        left,right=22,w-22
        bar_y=h*.48
        bar_h=max(30,min(54,h*.14))
        # Main scale spans 0..100; final hatched region is explicitly not utilization.
        for a,b,color in [(0,50,BLUE),(50,80,GREEN),(80,100,RED)]:
            x1=left+(right-left)*a/120
            x2=left+(right-left)*b/120
            self.create_rectangle(x1,bar_y-bar_h/2,x2,bar_y+bar_h/2,fill=color,outline="")
        x100=left+(right-left)*100/120
        self.create_rectangle(x100,bar_y-bar_h/2,right,bar_y+bar_h/2,
                              fill="#25101b",outline=RED,width=1)
        for xx in range(int(x100-10),int(right+bar_h),12):
            self.create_line(xx,bar_y+bar_h/2,xx+bar_h,bar_y-bar_h/2,
                             fill="#8d293a",width=2)
        self.create_rectangle(left,bar_y-bar_h/2,right,bar_y+bar_h/2,outline="#1c526b",width=1)
        for pct in range(0,121,10):
            x=left+(right-left)*pct/120
            major=pct%20==0 or pct==100
            self.create_line(x,bar_y+bar_h/2+3,x,bar_y+bar_h/2+(13 if major else 8),
                             fill=TEXT if major else MUTED,width=1)
            self.create_text(x,bar_y+bar_h/2+25,text=str(pct),fill=TEXT if major else MUTED,
                             font=("DejaVu Sans",8))
        # Marker follows the actual CPU load only; never moves into the boost hatch.
        marker=left+(right-left)*self.value/120
        self.create_line(marker,bar_y-bar_h/2-9,marker,bar_y+bar_h/2+10,
                         fill="#f3fbff",width=2)
        self.create_text(left,bar_y+bar_h/2+55,anchor="nw",text="Charge CPU actuelle",
                         fill=TEXT,font=("DejaVu Sans",11))
        self.create_text(right,bar_y+bar_h/2+55,anchor="ne",text="BOOST FRÉQUENCE : N/D",
                         fill=RED,font=("DejaVu Sans",10,"bold"))
        # Subtle technical grid and hatch gives the panel some depth without a background image.
        grid_y=bar_y+bar_h/2+83
        self.create_line(left,grid_y,right,grid_y,fill="#123349")
        self.create_text(left,grid_y+15,anchor="nw",text="0–100 % : utilisation CPU réelle",
                         fill=MUTED,font=("DejaVu Sans",9))
        self.create_text(right,grid_y+15,anchor="ne",text="Zone hachurée : fréquence turbo non mesurée",
                         fill=MUTED,font=("DejaVu Sans",9))


class FanControlGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("IATB-FanControl 0.5.0  |  THERMAL MONITOR")
        self.configure(bg=BG)
        # Keep the existing glass translucency and textured visual treatment.
        try: self.attributes("-alpha", 0.97)
        except tk.TclError: pass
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
        self.after(500, self.ensure_watchdog)
        self.refresh()

    def _build(self):
        style=ttk.Style(self); style.theme_use("clam")
        style.configure("TFrame",background=BG)
        style.configure("TLabel",background=BG,foreground=TEXT,font=FONT)
        style.configure("TButton",background="#0a2033",foreground=TEXT,
                        padding=(12,8),font=("DejaVu Sans",9,"bold"),
                        borderwidth=1,relief="flat",focuscolor=CYAN)
        style.map("TButton",background=[("active","#10415b"),("pressed","#082338")],
                  foreground=[("active","#ffffff")],relief=[("pressed","sunken")])
        style.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,
                        foreground=TEXT,arrowcolor=CYAN,padding=6,
                        bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,relief="flat")

        # Header: brand, machine identity, current fan controller.
        header=tk.Frame(self,bg="#050d18",height=78,
                        highlightbackground=LINE,highlightthickness=1,relief="flat",bd=0)
        header.pack(fill="x",padx=8,pady=(8,3))
        header.pack_propagate(False)
        # Layered metallic rail and subtle carbon etching across the header.
        tk.Frame(header,bg="#0b2a3d",height=3).place(x=0,y=0,relwidth=1)
        for xx in range(0,160,12):
            tk.Frame(header,bg="#15202c",width=4).place(x=xx,y=4,height=70)
        brand=tk.Frame(header,bg="#050d18"); brand.pack(side="left",fill="y",padx=14)
        tk.Label(brand,text="◢",bg="#050d18",fg=RED,
                 font=("DejaVu Sans",22,"bold")).pack(side="left",padx=(0,8))
        tk.Label(brand,text="IATB",bg="#050d18",fg=TEXT,
                 font=("DejaVu Sans",25,"italic","bold")).pack(side="left")
        tk.Frame(header,bg=CYAN,width=2).pack(side="left",fill="y",pady=12,padx=12)
        tk.Label(header,text="FANCONTROL\nMONITORING THERMIQUE  /  MacBookPro8,1",
                 justify="left",bg="#050d18",fg=TEXT,
                 font=("DejaVu Sans",10,"bold")).pack(side="left",padx=4)
        self.switch_button=ttk.Button(header,text="BASCULER VERS IATB",command=self.switch_controller)
        self.switch_button.pack(side="right",padx=(4,12),pady=14)
        self.status_label=tk.Label(header,text="●  DÉTECTION DU CONTRÔLEUR…",
                 bg="#062014",fg=GREEN,font=("DejaVu Sans",10,"bold"),
                 padx=12,pady=8,highlightbackground=GREEN,highlightthickness=1)
        self.status_label.pack(side="right",padx=4)

        nav=tk.Frame(self,bg="#040b14",highlightbackground=LINE,highlightthickness=1,relief="flat",bd=0)
        nav.pack(fill="x",padx=8,pady=(3,5))
        self.nav_buttons={}
        for label,page in [("∿  LIVE","LIVE"),("▤  HISTORIQUE DB","DB"),
                           ("⚙  RÈGLES","RULES"),("☷  RÉGLAGES","SETTINGS")]:
            btn=ttk.Button(nav,text=label,command=lambda p=page:self.show_page(p))
            btn.pack(side="left",padx=(0,7),ipadx=9)
            self.nav_buttons[page]=btn

        # Reserve bottom strips first so the main instrument panels get all remaining height.
        self.bottom=tk.Frame(self,bg="#050d18",highlightbackground=LINE,highlightthickness=1,relief="flat",bd=0)
        self.bottom.pack(fill="x",side="bottom",padx=8,pady=(3,7))
        tk.Frame(self.bottom,bg="#0e3146",height=3).place(x=0,y=0,relwidth=1)
        tk.Label(self.bottom,text="☷  SÉLECTION COURBE / RÈGLES",bg="#050d18",
                 fg=CYAN,font=("DejaVu Sans",9,"bold")).pack(side="left",padx=(12,8),pady=12)
        self.profile=ttk.Combobox(self.bottom,state="readonly",
                 values=("LINEAR — 4 références","STEP — paliers"),width=22)
        self.profile.pack(side="left",padx=5,pady=8)
        try:
            active=CORE.load_json(CURVE).get("interpolation","linear").lower()
        except Exception:
            active="linear"
        self.profile.set("LINEAR — 4 références" if active=="linear" else "STEP — paliers")
        ttk.Button(self.bottom,text="✓  APPLIQUER",command=self.apply_profile).pack(side="left",padx=5)
        ttk.Button(self.bottom,text="▰  Charger JSON…",command=self.load_custom_curve).pack(side="left",padx=5)
        ttk.Button(self.bottom,text="▤  Règles JSON…",command=self.load_custom_rules).pack(side="left",padx=5)

        self.footer=tk.Label(self,bg="#030a12",fg=MUTED,
             text="ⓘ  Contrôleur matériel détecté automatiquement  •  Rafraîchissement ~1 s",
             font=("DejaVu Sans",9),anchor="w",padx=14)
        self.footer.pack(fill="x",side="bottom",padx=8,pady=(0,3))

        self.content=tk.Frame(self,bg=BG); self.content.pack(fill="both",expand=True,padx=8,pady=3)
        self.live=tk.Frame(self.content,bg=BG); self.live.pack(fill="both",expand=True)
        self.live.grid_columnconfigure(0,weight=2,uniform="instrument")
        self.live.grid_columnconfigure(1,weight=1,uniform="instrument")
        self.live.grid_columnconfigure(2,weight=2,uniform="instrument")
        self.live.grid_rowconfigure(0,weight=5)
        self.live.grid_rowconfigure(1,weight=1,minsize=88)
        # Shared geometry rhythm: identical outer gutters and module spacing across the dashboard.
        self.content.grid_columnconfigure(0,weight=1)

        self.rpm=Gauge(self.live,"rpm"); self.rpm.grid(row=0,column=0,sticky="nsew",padx=4,pady=4)
        self.temp=Gauge(self.live,"temp"); self.temp.grid(row=0,column=1,sticky="nsew",padx=4,pady=4)
        self.load=LoadBar(self.live); self.load.grid(row=0,column=2,sticky="nsew",padx=4,pady=4)

        self.metrics=tk.Frame(self.live,bg=BG)
        self.metrics.grid(row=1,column=0,columnspan=3,sticky="nsew",padx=1,pady=(1,3))
        self.metric_labels={}
        cards=[
            ("action","⬡  RÈGLE ACTIVE","En attente"),
            ("segment","⌁  COURBE SÉLECTIONNÉE","Profil actif"),
            ("mbpfan","⚙  CONTRÔLEUR ACTIF","Détection en cours"),
            ("history","▤  HISTORIQUE","Base journalière"),
        ]
        for i,(key,title,subtitle) in enumerate(cards):
            self.metrics.grid_columnconfigure(i,weight=1,uniform="metric")
            box=tk.Frame(self.metrics,bg="#071725",highlightbackground=LINE,highlightthickness=1,relief="ridge",bd=1)
            box.grid(row=0,column=i,sticky="nsew",padx=4,pady=3)
            # Decorative etched top rail gives the status modules a layered hardware finish.
            rail=tk.Frame(box,bg=CYAN,height=2); rail.pack(fill="x",side="top")
            tk.Frame(box,bg="#0b2132",height=3).pack(fill="x",side="top")
            tk.Label(box,text=title,bg="#071725",fg=CYAN,
                     font=("DejaVu Sans",9,"bold"),anchor="w").pack(fill="x",padx=10,pady=(9,2))
            v=tk.Label(box,text=subtitle,bg="#071725",fg=GREEN if key=="mbpfan" else TEXT,
                     font=("DejaVu Sans",10,"bold"),wraplength=220,anchor="w",justify="left")
            v.pack(fill="x",padx=10,pady=(2,0))
            self.metric_labels[key]=v



    def admin_script(self):
        local = Path(__file__).resolve().parent.parent / "scripts" / "iatb-fan-admin.sh"
        installed = Path("/usr/local/lib/iatb-fan/iatb-fan-admin.sh")
        known_checkout = Path.home() / "Projets" / "IATB-FanControl-source" / "scripts" / "iatb-fan-admin.sh"
        if local.exists():
            return local
        if known_checkout.exists():
            return known_checkout
        return installed if installed.exists() else local

    def run_admin_action(self, action):
        helper = self.admin_script()
        if not helper.exists():
            raise RuntimeError("Script d’administration absent. Mets à jour le dépôt puis relance l’application.")
        command = ["pkexec", "/bin/bash", str(helper), action, str(CURVE), str(RULES)]
        return CORE.subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)

    def ensure_watchdog(self):
        try:
            load_state = CORE.subprocess.run(
                ["systemctl", "show", "-p", "LoadState", "--value", "iatb-fan-watchdog.service"],
                capture_output=True, text=True, timeout=3, check=False
            ).stdout.strip()
            active = CORE.service_state("iatb-fan-watchdog.service") == "active"
            if load_state != "loaded" or not active:
                result = self.run_admin_action("install")
                if result.returncode != 0:
                    detail = (result.stderr or result.stdout or "Installation annulée.").strip()
                    self.footer.configure(text=f"Watchdog non démarré : {detail[-220:]}")
                else:
                    self.footer.configure(text="Service watchdog installé et démarré.")
        except Exception as exc:
            self.footer.configure(text=f"Watchdog indisponible : {exc}")

    def watchdog_status(self):
        # Compatibility with an older installed iatb_fan.py.
        try:
            if hasattr(CORE, "watchdog_status"):
                return CORE.watchdog_status()
        except Exception:
            pass
        status_file = Path("/run/iatb-fan/watchdog-status.json")
        try:
            data = json.loads(status_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("controller") in ("iatb", "mbpfan", "conflict"):
                return data
        except (OSError, ValueError, TypeError):
            pass

        def state(unit):
            try:
                result = CORE.subprocess.run(
                    ["systemctl", "is-active", unit],
                    capture_output=True, text=True, timeout=3, check=False
                )
                return result.stdout.strip() or "unknown"
            except Exception:
                return "unknown"

        mbpfan = state("mbpfan.service")
        iatb = state("iatb-fan-controller.service")
        if mbpfan == "active" and iatb == "active":
            selected, message = "conflict", "Conflit : les deux services sont actifs."
        elif iatb == "active":
            selected, message = "iatb", "Service IATB actif."
        elif mbpfan == "active":
            selected, message = "mbpfan", "mbpfan actif."
        else:
            selected, message = "unknown", "Aucun contrôleur confirmé actif."
        return {"controller": selected, "version": "live-systemd-check", "message": message,
                "services": {"mbpfan.service": mbpfan,
                             "iatb-fan-controller.service": iatb}}

    def switch_controller(self):
        watchdog = self.watchdog_status()
        current = watchdog.get("controller", "unknown")
        target = "mbpfan" if current in ("iatb", "conflict") else "iatb"
        label = "mbpfan" if target == "mbpfan" else "IATB"
        self.switch_button.configure(state="disabled", text="BASCULE EN COURS…")
        self.update_idletasks()
        try:
            result = self.run_admin_action(target)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "Bascule annulée.").strip()
                messagebox.showerror("Bascule impossible", detail[-1200:])
            else:
                messagebox.showinfo("Contrôleur ventilateur", (result.stdout or f"Contrôle transféré vers {label}.").strip())
        except Exception as exc:
            messagebox.showerror("Contrôleur ventilateur", str(exc))
        finally:
            self.switch_button.configure(state="normal", text="BASCULER VERS " + ("MBPFAN" if target == "mbpfan" else "IATB"))
            self.after(500, self.refresh)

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
            rules_view=CORE.load_json(RULES).copy(); rules_view.pop("mode", None)
            text.insert("1.0",json.dumps(rules_view,ensure_ascii=False,indent=2)+"\n\nTHERMAL_MAX > THERMAL_GUARD > POWERFUL > LOW_IDLE > CURVE")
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

    def sync_hardware_config(self):
        if self.watchdog_status().get("controller") != "iatb":
            return
        try:
            result = self.run_admin_action("sync")
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "Synchronisation impossible.").strip()
                messagebox.showerror("Réglages matériels", detail[-1200:])
            else:
                self.footer.configure(text="Réglages synchronisés avec le contrôleur IATB.")
        except Exception as exc:
            messagebox.showerror("Réglages matériels", str(exc))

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
            self.sync_hardware_config()
            messagebox.showinfo("Profil appliqué",f"{curve.get('name')}\nSauvegarde précédente : {backup.name if backup.exists() else 'aucune'}")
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
            self.sync_hardware_config()
            self.refresh(); messagebox.showinfo("Courbe chargée",f"Configuration validée. Sauvegarde : {backup.name}")
        except Exception as exc:messagebox.showerror("Courbe invalide",str(exc))

    def load_custom_rules(self):
        path=filedialog.askopenfilename(title="Choisir les règles JSON",filetypes=[("Configuration JSON","*.json"),("Tous les fichiers","*")])
        if not path:return
        try:
            rules=CORE.load_json(Path(path))
            if rules.get("zero_rpm",{}).get("enabled",False):
                raise ValueError("ZERO RPM doit être désactivé.")
            backup=RULES.with_name("rules.json.backup-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(RULES,backup); shutil.copy2(path,RULES)
            self.engine=CORE.load_rule_engine(); self.sync_hardware_config(); self.refresh()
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
            action=str(data.get("action","N/D")).replace("_"," ")
            curve=CORE.load_json(CURVE)
            interpolation=str(curve.get("interpolation","linear")).lower()
            profile_title="LINEAR — 4 références" if interpolation=="linear" else "STEP — paliers"
            points=curve.get("points",[])
            if interpolation=="linear":
                detail=" | ".join(f"{p.get('temp_c')}°C:{p.get('percent')}%" for p in points[:4])
            else:
                detail="39°C MINI | 40°C:50% | 70°C:70% | 86°C:100%"
            fan_state=str(data.get("mbpfan","N/D"))
            watchdog=self.watchdog_status()
            watchdog_controller=str(watchdog.get("controller","unknown"))
            controller_status={}
            try:
                controller_status=json.loads(Path("/run/iatb-fan/controller-status.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            if watchdog_controller == "iatb" and controller_status:
                target_rpm=controller_status.get("fan_target_rpm", data.get("fan",{}).get("output"))
                actual_rpm=controller_status.get("fan_actual_rpm", data.get("fan",{}).get("rpm"))
                self.rpm.set_value(target_rpm, actual_rpm)
                action=str(controller_status.get("action",action)).replace("_"," ")
            else:
                self.rpm.set_value(data.get("fan",{}).get("output") or data.get("fan",{}).get("rpm"),
                                   data.get("fan",{}).get("rpm"))
            watchdog_state="absent" if not watchdog.get("version") else ("CONFLIT" if watchdog_controller=="conflict" else "actif")
            if watchdog_controller == "iatb":
                controller_label="IATB"
            elif watchdog_controller == "mbpfan":
                controller_label="MBPFAN"
            elif watchdog_controller == "conflict":
                controller_label="CONFLIT"
            else:
                controller_label="INCONNU"
            history_text=f"Base journalière : OK\\n{datetime.now().strftime('%Y-%m-%d')}"
            values={
                "action":f"{action}\\nProtection thermique / règle active",
                "segment":f"{profile_title}\\n{detail}",
                "mbpfan":f"{controller_label}\\nmbpfan : {fan_state} | Watchdog : {watchdog_state}",
                "history":history_text,
            }
            for key,val in values.items():
                self.metric_labels[key].configure(text=val)
            if watchdog_controller == "iatb":
                self.status_label.configure(text="●  IATB PILOTE LES VENTILATEURS",fg=GREEN)
                self.switch_button.configure(text="BASCULER VERS MBPFAN")
                self.footer.configure(text=f"Contrôleur : IATB  •  Consigne : {controller_status.get('fan_target_rpm','N/D')} RPM  •  Mesure : {controller_status.get('fan_actual_rpm','N/D')} RPM")
            elif watchdog_controller == "mbpfan":
                self.status_label.configure(text="●  MBPFAN PILOTE LES VENTILATEURS",fg=GREEN)
                self.switch_button.configure(text="BASCULER VERS IATB")
                self.footer.configure(text=f"Contrôleur : mbpfan  •  Vitesse mesurée : {data.get('fan',{}).get('rpm','N/D')} RPM  •  Watchdog : {watchdog_state}")
            elif watchdog_controller == "conflict":
                self.status_label.configure(text="⚠ CONFLIT DE CONTRÔLE",fg=RED)
                self.switch_button.configure(text="BASCULER VERS MBPFAN")
            else:
                self.status_label.configure(text="⚠ CONTRÔLEUR INCONNU",fg=ORANGE)
            errors=[data.get("curve_error"),data.get("rules_error")]
            if any(errors): self.status_label.configure(text="⚠ ERREUR CONFIGURATION",fg=ORANGE)
        except Exception as exc:
            self.status_label.configure(text="⚠ ERREUR CAPTEURS",fg=RED)
            self.footer.configure(text=str(exc))
        if self.winfo_exists(): self.after(1000,self.refresh)

if __name__=="__main__":
    FanControlGUI().mainloop()
