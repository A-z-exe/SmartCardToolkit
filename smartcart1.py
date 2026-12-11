# -*- coding: utf-8 -*-
"""
SmartCart v3 - Smart Card Security Testing Simulator (ACR38 / PC-SC)
--------------------------------------------------------------------
Graphical workflow:
  1. Reader detection
  2. Card insert / remove events
  3. Chip / algorithm identification (graphical)
  4. Chip part analysis (PBOC applications, FCI, GET DATA)
  5. Click an application -> view its info, PIN gate when auth is required
  6. Card-type module selector (Phone / SIM / Fuel / NFC / Auto) with a
     graphical simulator of the target terminal and PIN-driven flow.

NOTE: All card communication is READ-ONLY. Protected data requires the
issuer's SAM/keys and is not bypassed here. The simulator is visual.
Windows ACR38 driver bug workaround: APDUs are sent as case-3 (no trailing
Le) and 61xx is handled with GET RESPONSE, because case-4 APDUs are
rejected with ERROR_INVALID_PARAMETER (0x57) on some Windows builds.

Card identification library (carddb/): a data-driven catalog of 1000+
card models (JCOP, MIFARE/DESFire, SIM/USIM, SLE, eID, PBOC/EMV applets...)
matched by ATR prefix + historical bytes + discovered AIDs, scored with an
explicit confidence level. See README.md / carddb/generator.py.
"""
import queue
import threading
import traceback
import webbrowser
from datetime import datetime

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

# pure PC/SC & ISO 7816 helpers (no GUI / reader dependency)
from cardlib import (
    hex_str, parse_hex, SW_TEXT, sw_name,
    CARD_SIGNATURES, guess_chip, parse_atr,
    parse_tlv, tlv_find, ascii_str,
)

try:
    from smartcard.System import readers
    from smartcard.Exceptions import NoCardException, CardConnectionException
    from smartcard.util import toHexString, toBytes
    from smartcard.CardMonitoring import CardMonitor, CardObserver
    HAS_PYSCARD = True
except Exception as e:
    HAS_PYSCARD = False
    PYSCARD_ERR = str(e)
    # graceful fallback so the module still imports without pyscard
    toHexString = hex_str
    toBytes = parse_hex

# ---- card identification library (1000+ models, data driven) -------------
try:
    import carddb
    _CARDB = carddb.load()
except Exception:
    carddb = None
    _CARDB = None

# ---- production order / spec-sheet module (pure, no GUI) ------------------
try:
    import cardproduction
    _CARDPROD = cardproduction
except Exception:
    cardproduction = None
    _CARDPROD = None


def carddb_match_lines(atr_hex, aids=()):
    """Best matches from the catalog for the 'Card Library' display.

    Returns a list of 'NN%  Family - Model (confidence)' strings, or [] when
    the library is unavailable / nothing is known (callers fall back to the
    legacy guess_chip() hint)."""
    if _CARDB is None:
        return []
    try:
        return ["%3d%%  %s - %s (%s)" % (m.score, m.family, m.model,
                                         m.entry.get("confidence", ""))
                for m in _CARDB.identify(atr_hex, aids=aids)[:5]]
    except Exception:
        return []


def pin_sw_advice(s1, s2):
    """Interpret a VERIFY response, never telling the user to keep retrying.

    Returns ``(kind, title, text)`` where kind is one of ``ok``, ``wrong``,
    ``blocked``, ``unsupported``, ``length`` or ``other``. Pure function so
    the wording and the "stop retrying" rules are unit-testable without Tk.
    """
    s1 &= 0xFF
    s2 &= 0xFF
    if (s1, s2) == (0x90, 0x00):
        return ("ok", "PIN", "PIN correct (9000). Chip reading unlocked.")
    if s1 == 0x63 and (s2 & 0xF0) == 0xC0:
        return ("wrong", "PIN",
                "Wrong PIN. Tries left: %d" % (s2 & 0x0F))
    if (s1, s2) == (0x69, 0x83):
        return ("blocked", "PIN blocked",
                "The chip reports 6983: the PIN retry counter is exhausted.\n\n"
                "Only the issuer can unblock or reissue this card. Do NOT send\n"
                "further VERIFY commands - read-only analysis is still safe.")
    if (s1, s2) == (0x67, 0x00):
        return ("length", "Wrong length",
                "The card rejected the data length (6700). This application does\n"
                "not accept an ISO 9564 format-2 (8-byte) PIN block.\n\n"
                "Do not keep trying PIN formats: on this card family the 4-digit\n"
                "password is usually an online fuel-service password, not a chip PIN.")
    if s1 == 0x94:
        return ("unsupported", "No chip PIN",
                "SW=%02X%02X: this application publishes no usable ISO PIN\n"
                "reference. It is NOT asking for a PIN, so do not retry -\n"
                "read-only analysis is safe." % (s1, s2))
    if (s1, s2) == (0x6A, 0x86):
        return ("other", "PIN",
                "SW=6A86: incorrect P1/P2. This application accepts P2=00 only.")
    if (s1, s2) == (0x6A, 0x88):
        return ("unsupported", "No chip PIN",
                "SW=6A88: referenced PIN data not found. This card has no\n"
                "on-chip PIN for this application; do not retry.")
    if s1 in (0x69, 0x62):
        return ("other", "Authentication required",
                "SW=%02X%02X (%s). The application needs authentication that this\n"
                "reader cannot provide (issuer SAM/keys); retrying the PIN will not help."
                % (s1, s2, sw_name(s1, s2)))
    return ("other", "PIN", "Response: %02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))


def now():
    return datetime.now().strftime("%H:%M:%S")


# ---------------------------------------------------------------------------
# Graphical simulator
# ---------------------------------------------------------------------------
class DeviceCanvas(tk.Canvas):
    """Draws a simplified terminal and animates the card insertion."""

    def __init__(self, master):
        super().__init__(master, bg=THEME["CANVAS_BG"], highlightthickness=0,
                         height=300)
        self.module = "auto"
        self.card_at = 0.0
        self.animating = False
        self.draw()

    def retheme(self):
        """Re-apply the active palette's canvas colors (live theme switch)."""
        self.configure(bg=THEME["CANVAS_BG"])
        self.draw()

    def set_module(self, module):
        self.module = module
        self.card_at = 0.0
        self.draw()

    def animate_insert(self, done=None):
        self.card_at = 0.0
        self.animating = True
        self._step(done)

    def _step(self, done):
        if not self.animating:
            return
        self.card_at += 0.08
        self.draw()
        if self.card_at >= 1.0:
            self.card_at = 1.0
            self.animating = False
            self.draw()
            if done:
                done()
        else:
            self.after(30, lambda: self._step(done))

    def clear(self):
        self.delete("all")

    def draw(self):
        self.clear()
        m = self.module
        if m == "phone":
            self._draw_payphone()
        elif m == "sim":
            self._draw_sim_phone()
        elif m == "fuel":
            self._draw_fuel_pump()
        elif m == "nfc":
            self._draw_nfc()
        else:
            self._draw_generic()

    def _label(self, text, color=None):
        self.create_text(self.winfo_width() // 2 or 320, 22, text=text,
                         fill=color or THEME["OK"], font=("Segoe UI", 11, "bold"))

    def _slot(self, x, y, w, h=10):
        self.create_rectangle(x, y, x + w, y + h, fill="#05080c", outline="#3b4a5a", width=2)
        self.create_rectangle(x + 3, y + 3, x + w - 3, y + 3, fill="#1b2733")

    def _card(self, x, y, w=46, h=30, label="CARD"):
        self.create_rectangle(x, y, x + w, y + h, fill="#d9c27a", outline="#7a6a35", width=2)
        self.create_rectangle(x + 4, y + 4, x + 18, y + h - 4, fill="#b79a4c")
        self.create_text(x + w // 2 + 6, y + h // 2, text=label, fill="#36301a",
                         font=("Consolas", 7, "bold"))

    def _draw_generic(self):
        cx = (self.winfo_width() or 640) // 2
        self.create_rectangle(cx - 120, 90, cx + 120, 240, fill="#243241", outline="#4a5d70", width=2)
        self.create_rectangle(cx - 90, 110, cx + 90, 150, fill="#0b2b22", outline="#2f6b57")
        self.create_text(cx, 130, text="SMART CARD READER", fill="#79e0b6", font=("Consolas", 10, "bold"))
        self._slot(cx - 60, 175, 120)
        self._label("ACR38 - IDENTIFICATION MODE")
        x = cx - 60 + int(self.card_at * 120) - 120
        self._card(max(cx - 200, x), 168, label="CHIP")
        self.create_text(cx, 265, text="Insert card to begin",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 9))

    def _draw_payphone(self):
        cx = (self.winfo_width() or 640) // 2
        self.create_rectangle(cx - 110, 70, cx + 110, 250, fill="#263746", outline="#4d6378", width=3)
        # handset
        self.create_rectangle(cx - 100, 85, cx - 70, 165, fill="#111a22", outline="#3a4b5c", width=2)
        self.create_oval(cx - 104, 78, cx - 66, 100, fill="#111a22", outline="#3a4b5c", width=2)
        self.create_oval(cx - 104, 150, cx - 66, 172, fill="#111a22", outline="#3a4b5c", width=2)
        # display
        self.create_rectangle(cx - 50, 90, cx + 95, 130, fill="#0d2b22", outline="#2f6b57")
        self.create_text(cx + 22, 110, text="PUBLIC PHONE", fill="#7fe3b7", font=("Consolas", 9, "bold"))
        # keypad
        for r in range(4):
            for c in range(3):
                kx = cx - 45 + c * 30
                ky = 138 + r * 22
                self.create_rectangle(kx, ky, kx + 24, ky + 16, fill="#c8d2da", outline="#7d8d99")
        # slot
        self._slot(cx - 50, 232, 100)
        x = cx - 50 + int(self.card_at * 100) - 100
        self._card(max(cx - 160, x), 226, label="PHONE")
        self._label("PUBLIC PAYPHONE SIMULATOR")
        self.create_text(cx, 275, text="Card slot -> phone card",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 9))

    def _draw_sim_phone(self):
        cx = (self.winfo_width() or 640) // 2
        self.create_round_rect = None
        self.create_rectangle(cx - 70, 60, cx + 70, 250, fill="#1c2733", outline="#486078", width=3)
        self.create_rectangle(cx - 58, 80, cx + 58, 145, fill="#0c2a21", outline="#2f6b57")
        self.create_text(cx, 112, text="GSM / SIM", fill="#7fe3b7", font=("Consolas", 10, "bold"))
        for r in range(4):
            for c in range(3):
                kx = cx - 52 + c * 32
                ky = 155 + r * 20
                self.create_rectangle(kx, ky, kx + 26, ky + 14, fill="#33465a", outline="#63798f")
        self._slot(cx - 45, 236, 90)
        x = cx - 45 + int(self.card_at * 90) - 90
        self._card(max(cx - 130, x), 230, w=34, h=26, label="SIM")
        self._label("SIM CARD TERMINAL")
        self.create_text(cx, 275, text="Insert SIM to register on network",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 9))

    def _draw_fuel_pump(self):
        cx = (self.winfo_width() or 640) // 2
        self.create_rectangle(cx - 95, 55, cx + 95, 255, fill="#28333b", outline="#5a6b76", width=3)
        self.create_rectangle(cx - 75, 75, cx + 75, 130, fill="#0d2b22", outline="#2f6b57")
        self.create_text(cx, 92, text="FUEL", fill="#7fe3b7", font=("Consolas", 11, "bold"))
        self.create_text(cx, 112, text="L  0.00", fill="#a9f0cf", font=("Consolas", 10))
        # hose
        self.create_line(cx + 95, 110, cx + 140, 150, cx + 135, 225, fill="#222c33", width=8)
        self._slot(cx - 55, 225, 110)
        x = cx - 55 + int(self.card_at * 110) - 110
        self._card(max(cx - 160, x), 219, label="FUEL")
        self._label("FUEL PUMP TERMINAL")
        self.create_text(cx, 275, text="Insert fuel card to authorise",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 9))

    def _draw_nfc(self):
        cx = (self.winfo_width() or 640) // 2
        self.create_oval(cx - 85, 90, cx + 85, 230, fill="#16232e", outline="#3f5b70", width=3)
        for r in (40, 65, 90):
            self.create_arc(cx - r, 130 - r, cx + r, 130 + r, start=30, extent=300,
                            style="arc", outline="#2f7d64", width=2)
        self._label("NFC / CONTACTLESS READER")
        self.create_text(cx, 250, text="Hold card near reader",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 9))
        self.create_text(cx, 270, text="(contactless - no mechanical slot)",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 8))


# ---------------------------------------------------------------------------
# Zoomed chip module / contact map (matches the photographed module)
# ---------------------------------------------------------------------------
class ChipModuleCanvas(tk.Canvas):
    CONTACTS = [
        ("C1", "VCC"), ("C2", "RST"), ("C3", "CLK"), ("C4", "NC"),
        ("C5", "GND"), ("C6", "VPP"), ("C7", "I/O"), ("C8", "NC"),
    ]

    # (title, description). PIN column says whether accessing card data
    # through/for this pin needs a PIN/password.
    CONTACT_INFO = {
        "C1": ("C1 - VCC (power input)",
               "Role: the reader feeds the chip its operating voltage (5V/3V) here.\n"
               "Part of: power delivery - no data passes this pad.\n"
               "PIN needed: NO - it is a physical power line."),
        "C2": ("C2 - RST (reset)",
               "Role: the reader pulses this line to reset / restart the chip.\n"
               "Part of: control lines - no data passes this pad.\n"
               "PIN needed: NO."),
        "C3": ("C3 - CLK (clock)",
               "Role: clock signal that keeps reader and chip in step.\n"
               "Part of: control lines - no data passes this pad.\n"
               "PIN needed: NO."),
        "C4": ("C4 - NC (not connected)",
               "Role: reserved pad on the ISO 7816 contact map, unused on this module.\n"
               "PIN needed: N/A."),
        "C5": ("C5 - GND (ground)",
               "Role: ground reference for all signal lines.\n"
               "PIN needed: NO."),
        "C6": ("C6 - VPP (programming voltage)",
               "Role: high voltage used ONLY when (re)programming blank cards; idle in normal use.\n"
               "PIN needed: NO for this line - but the card must be unlocked / blank\n"
               "(no PIN lock, no security block) for programming to succeed."),
        "C7": ("C7 - I/O (two-way data)",
               "Role: the ONLY data line. Every command you send - SELECT, READ BINARY,\n"
               "GET BALANCE, VERIFY PIN - physically travels through this pad.\n"
               "PIN needed: the line itself needs none, BUT reading or writing\n"
               "PROTECTED card data goes through it and DOES require the card's PIN."),
        "C8": ("C8 - NC (not connected)",
               "Role: reserved pad.\n"
               "PIN needed: N/A."),
    }

    def __init__(self, master):
        super().__init__(master, bg=THEME["CANVAS_BG"], highlightthickness=0,
                         height=200)
        self.has_card = False
        self.atr = ""
        self.info_text = None  # caller attaches a widget to show contact details
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.draw()

    def retheme(self):
        """Re-apply the active palette's canvas colors (live theme switch)."""
        self.configure(bg=THEME["CANVAS_BG"])
        self.draw()

    def set_card(self, atr="", present=False):
        self.atr = atr
        self.has_card = present
        self.draw()
        if self.info_text is not None:
            self.info_text.delete("1.0", tk.END)
            if present:
                self.info_text.insert("1.0", "Click any contact pad (C1-C8) to see its role and whether a PIN is needed.")
            else:
                self.info_text.insert("1.0", "No card - insert a card to enable the contact map.")

    def _on_click(self, e):
        if not self.has_card:
            return
        for t in self.gettags(e.x, e.y):
            if t.startswith("pad_"):
                self._show_contact(t[4:])
                return
        self._show_contact(None)

    def _show_contact(self, name):
        info = self.info_text
        if info is None:
            return
        info.delete("1.0", tk.END)
        if name is None:
            info.insert("1.0", "Click any contact pad (C1-C8) to see its role and whether a PIN is needed.")
        else:
            title, desc = self.CONTACT_INFO[name]
            info.insert("1.0", title + "\n" + desc)

    def _on_motion(self, e):
        hover = self.has_card and any(t.startswith("pad_") for t in self.gettags(e.x, e.y))
        self.configure(cursor="hand2" if hover else "arrow")

    def draw(self):
        self.delete("all")
        W = self.winfo_width() or 500
        H = self.winfo_height() or 200
        cx = W // 2
        cy = H // 2 + 6
        if not self.has_card:
            self.create_text(cx, cy, text="No card inserted - chip contacts hidden",
                             fill=THEME["CANVAS_DIM"], font=("Segoe UI", 10))
            return

        # Module body: bevelled gold rectangle like the photo
        mw, mh = 200, 130
        x0, y0 = cx - mw // 2, cy - mh // 2
        x1, y1 = x0 + mw, y0 + mh
        cut = 14
        pts = [x0 + cut, y0, x1 - cut, y0, x1, y0 + cut,
               x1, y1 - cut, x1 - cut, y1, x0 + cut, y1,
               x0, y1 - cut, x0, y0 + cut]
        self.create_polygon(pts, fill="#cdb673", outline="#6e5a2c", width=2)

        # Eight contacts, two columns of four, like an ISO7816 / SIM module
        padw, padh = 36, 20
        for i, (name, func) in enumerate(self.CONTACTS):
            col, row = i // 4, i % 4
            px0 = x0 + 26 + col * 90
            py0 = y0 + 20 + row * 26
            self.create_rectangle(px0, py0, px0 + padw, py0 + padh,
                                  fill="#e6d094", outline="#7a6635", width=1,
                                  tags=("pad", "pad_" + name))
            self.create_text(px0 + padw // 2, py0 + padh // 2, text=name,
                             fill="#33291a", font=("Consolas", 8, "bold"),
                             tags=("pad", "pad_" + name))

        # Central die / test pad
        self.create_rectangle(cx - 13, cy - 9, cx + 13, cy + 17,
                              fill="#b9a05f", outline="#6e5a2c", width=2)
        self.create_text(cx, cy + 4, text="DIE", fill="#3a2f18",
                         font=("Consolas", 7, "bold"))

        # Insertion hint + legend + ATR
        self.create_text(x0, y0 - 12, text="contact side up / insert in arrow direction",
                         fill=THEME["CANVAS_DIM"], font=("Segoe UI", 8), anchor="w")
        self.create_text(cx, y1 + 14,
                         text="C1 VCC | C2 RST | C3 CLK | C4 - | C5 GND | C6 VPP | C7 I/O | C8 -",
                         fill=THEME["CANVAS_DIM"], font=("Consolas", 8))
        self.create_text(cx, y1 + 28, text="ATR: " + (self.atr or "-"),
                         fill=THEME["CANVAS_DIM"], font=("Consolas", 8))


# ---------------------------------------------------------------------------
# Observer
# ---------------------------------------------------------------------------
class CardEvents(CardObserver):
    def __init__(self, app):
        self.app = app

    def update(self, observable, actions):
        added, removed = actions
        self.app.uiq.put(("card_event", len(added), len(removed)))


# ---------------------------------------------------------------------------
# Design tokens - single source of truth for the professional UI.
# Two complete palettes: 'light' (default, clean white/slate) and 'dark'
# (deep navy-slate). The module-level THEME is re-bound at runtime by
# SmartCardApp._toggle_theme(); widgets read the palette at create/draw
# time, so a switch re-themes the whole app live.
# ---------------------------------------------------------------------------
_THEME_FONTS = {
    "FONT":       ("Segoe UI", 10),
    "FONT_TITLE": ("Segoe UI", 15, "bold"),
    "FONT_SUB":   ("Segoe UI", 9),
    "FONT_MONO":  ("Consolas", 10),
}

THEMES = {
    # clean, bright professional theme (default)
    "light": {
        "BG":         "#f4f6f9",   # app background (soft slate white)
        "SURFACE":    "#ffffff",   # raised fields / inputs
        "SURFACE2":   "#fbfcfe",   # elevated fields (treeview)
        "SURFACE3":   "#e9eef5",   # hover
        "CONSOLE_BG": "#eef2f7",   # log / console surfaces
        "BORDER":     "#c9d4e0",   # outlines
        "BORDER_LT":  "#aebfcf",   # lighter outline
        "TEXT":       "#1f2a3a",   # primary text
        "TEXT_DIM":   "#5f6f82",   # secondary text
        "ACCENT":     "#2563eb",   # primary action / selection (blue)
        "ACCENT_HOV": "#1e50c8",
        "ACCENT_SOFT":"#e8f0fe",   # accent-tinted panel
        "OK":         "#0f9d58",
        "WARN":       "#b45309",
        "ERR":        "#c5221f",
        "CANVAS_BG":  "#e9eef5",   # terminal / chip-map canvases
        "CANVAS_DIM": "#5f6f82",   # canvas hint text
    },
    # deep navy-slate theme (GitHub-dark inspired, tuned for contrast)
    "dark": {
        "BG":         "#0d1117",   # app background (deep navy-slate)
        "SURFACE":    "#161b22",   # raised fields / inputs
        "SURFACE2":   "#1c2430",   # elevated fields (treeview, inputs)
        "SURFACE3":   "#27313f",   # hover
        "CONSOLE_BG": "#0a0d12",   # darker log / console surfaces
        "BORDER":     "#2e3a4a",   # outlines
        "BORDER_LT":  "#41506a",   # lighter outline
        "TEXT":       "#e6edf3",   # primary text
        "TEXT_DIM":   "#8b98a9",   # secondary text
        "ACCENT":     "#4dabf7",   # primary action / selection (blue)
        "ACCENT_HOV": "#339af0",
        "ACCENT_SOFT":"#1f3040",   # accent-tinted panel
        "OK":         "#2ea043",
        "WARN":       "#e3b341",
        "ERR":        "#f85149",
        "CANVAS_BG":  "#10151d",   # terminal / chip-map canvases
        "CANVAS_DIM": "#62748a",   # canvas hint text
    },
}
for _k, _v in THEMES.items():
    _v.update(_THEME_FONTS)

THEME = THEMES["light"]


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class SmartCardApp:
    MODULES = [
        ("phone", "1 - Phone card (payphone)"),
        ("sim", "2 - SIM card"),
        ("fuel", "3 - Fuel card"),
        ("nfc", "4 - NFC card"),
        ("auto", "5 - Auto detect"),
    ]

    def __init__(self, root):
        self.root = root
        self.root.title("SmartCart v3 - Card Security Testing & Production Suite (@A-z-exe)")
        self.root.geometry("1120x820")
        self.root.minsize(940, 700)
        # try to set a professional icon
        try:
            # prefer an icon if available in local dir
            import os
            icon_path = os.path.join(os.path.dirname(__file__), "icon.ico")
            if os.path.exists(icon_path):
                self.root.iconbitmap(icon_path)
        except Exception:
            pass
        self.uiq = queue.Queue()
        self.conn = None
        self.reader = None
        self.monitor = None
        self.observer = None
        self.atr = ""
        self.module = tk.StringVar(value="auto")
        self.card_present = False
        self.apps = []                 # discovered PBOC applications
        self.selected_app = None
        self.pin_ok = False
        self.pin_dialog_open = False
        self.pin_required = False
        self.pin_blocked = False

        self._build()
        self.root.after(250, self._poll)
        self.root.after(1500, self._refresh_reader)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        if not HAS_PYSCARD:
            self.log("pyscard missing: " + PYSCARD_ERR)

    # ---------------- UI ----------------
    def _apply_theme(self):
        """Configure the dark, professional ttk look for every widget class.

        Design decision: the whole app sits on a uniform dark BG; sections are
        'outlined cards' (a 1px border + accent title) so interior labels never
        clash with the card fill. Inputs / tables / consoles use raised tones.
        """
        P = THEME
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        self.root.configure(bg=P["BG"])
        opt = self.root.option_add
        opt("*Font", P["FONT"])
        opt("*Background", P["BG"])
        opt("*Foreground", P["TEXT"])
        opt("*EntryBackground", P["SURFACE"])
        opt("*EntryForeground", P["TEXT"])
        opt("*EntryInsertbackground", P["ACCENT"])
        opt("*HighlightColor", P["ACCENT"])
        opt("*HighlightBackground", P["SURFACE"])
        opt("*SelectBackground", P["ACCENT"])
        opt("*SelectForeground", "white")
        # combobox dropdown (Tk-drawn listbox)
        opt("*TCombobox*Listbox.background", P["SURFACE"])
        opt("*TCombobox*Listbox.foreground", P["TEXT"])
        opt("*TCombobox*Listbox.selectBackground", P["ACCENT"])
        opt("*TCombobox*Listbox.selectForeground", "white")
        opt("*TMenu.background", P["SURFACE"])
        opt("*TMenu.foreground", P["TEXT"])
        opt("*TMenu.activeBackground", P["ACCENT"])
        opt("*TMenu.activeForeground", "white")

        # --- labels
        style.configure("TLabel", background=P["BG"], foreground=P["TEXT"], font=P["FONT"])
        style.configure("Title.TLabel", font=P["FONT_TITLE"], foreground=P["ACCENT"],
                        background=P["BG"])
        style.configure("Sub.TLabel", font=P["FONT_SUB"], foreground=P["TEXT_DIM"],
                        background=P["BG"])
        style.configure("Status.TLabel", font=("Segoe UI", 10, "bold"), foreground=P["TEXT"],
                        background=P["BG"])

        # --- frames / cards (LabelFrame = outlined card)
        style.configure("TFrame", background=P["BG"])
        style.configure("TLabelFrame", background=P["BG"], bordercolor=P["BORDER"],
                        borderwidth=1, relief="solid", padding=(14, 12))
        style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"),
                        foreground=P["ACCENT"], background=P["ACCENT_SOFT"],
                        padding=(9, 2, 9, 2))
        # accent-tinted card for primary panels
        style.configure("Accent.TLabelFrame", background=P["ACCENT_SOFT"],
                        bordercolor=P["ACCENT"], borderwidth=1, relief="solid",
                        padding=(14, 12))
        style.configure("Accent.TLabelframe.Label", foreground="#bfe0ff",
                        background=P["ACCENT"], padding=(9, 2, 9, 2))

        # --- notebook / tabs
        style.configure("TNotebook", background=P["BG"], borderwidth=0, tabmargins=(6, 6, 6, 0))
        style.configure("TNotebook.Tab", background=P["SURFACE"], foreground=P["TEXT_DIM"],
                        font=("Segoe UI", 10, "bold"), padding=(16, 8), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", P["ACCENT"])],
                  foreground=[("selected", "white"), ("!selected", P["TEXT_DIM"])])

        # --- buttons
        style.configure("TButton", background=P["SURFACE"], foreground=P["TEXT"],
                        bordercolor=P["BORDER_LT"], relief="solid", borderwidth=1,
                        padding=(14, 7), font=P["FONT"], focusthickness=0,
                        focuscolor=P["ACCENT"])
        style.map("TButton",
                  background=[("active", P["SURFACE3"]), ("disabled", P["SURFACE"])],
                  foreground=[("disabled", P["TEXT_DIM"])])
        style.configure("Accent.TButton", background=P["ACCENT"], foreground="white",
                        bordercolor=P["ACCENT"], relief="solid", borderwidth=1,
                        padding=(16, 8), font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton", background=[("active", P["ACCENT_HOV"])])

        # --- entries / combobox
        style.configure("TEntry", fieldbackground=P["SURFACE"], foreground=P["TEXT"],
                        insertcolor=P["ACCENT"], bordercolor=P["BORDER_LT"],
                        relief="solid", borderwidth=1, padding=7)
        style.configure("TCombobox", fieldbackground=P["SURFACE"], background=P["SURFACE"],
                        arrowcolor=P["TEXT_DIM"], bordercolor=P["BORDER_LT"],
                        relief="solid", borderwidth=1, padding=7)
        style.map("TCombobox",
                  fieldbackground=[("readonly", P["SURFACE"])])
        style.configure("TCombobox.PopdownButton", background=P["SURFACE3"],
                        arrowcolor=P["TEXT_DIM"])

        # --- checkbutton / radiobutton
        style.configure("TCheckbutton", background=P["BG"], foreground=P["TEXT"],
                        indicatorcolor=P["SURFACE"], indicatorbordercolor=P["BORDER_LT"],
                        focuscolor=P["ACCENT"])
        style.map("TCheckbutton", background=[("active", P["BG"])])
        style.configure("TRadiobutton", background=P["BG"], foreground=P["TEXT"],
                        indicatorcolor=P["SURFACE"], indicatorbordercolor=P["BORDER_LT"],
                        focuscolor=P["ACCENT"])
        style.map("TRadiobutton", background=[("active", P["BG"])])

        # --- treeview
        style.configure("Treeview", background=P["SURFACE"], fieldbackground=P["SURFACE"],
                        foreground=P["TEXT"], rowheight=26, borderwidth=0, font=P["FONT"])
        style.configure("Treeview.Heading", background=P["SURFACE3"], foreground=P["TEXT_DIM"],
                        font=("Segoe UI", 9, "bold"), relief="flat", padding=(8, 5))
        style.map("Treeview",
                  background=[("selected", P["ACCENT"])],
                  foreground=[("selected", "white")])

        # --- scrollbar
        style.configure("Vertical.TScrollbar", background=P["SURFACE3"],
                        troughcolor=P["SURFACE"], bordercolor=P["SURFACE"],
                        arrowcolor=P["TEXT_DIM"], relief="solid")
        style.map("Vertical.TScrollbar", background=[("active", P["BORDER_LT"])])

    def _console(self, widget, bg=None):
        """Give a tk.Text / ScrolledText a dark monospace 'console' look."""
        P = THEME
        widget.configure(
            bg=bg or P["CONSOLE_BG"], fg=P["TEXT"], insertbackground=P["ACCENT"],
            selectbackground=P["ACCENT"], selectforeground="white",
            relief="flat", highlightthickness=1, highlightbackground=P["BORDER"],
            highlightcolor=P["ACCENT"], font=P["FONT_MONO"], padx=8, pady=6, wrap="word")
        return widget

    def _toggle_theme(self):
        """Switch between light and dark palettes, re-theming all widgets live."""
        new = "dark" if self.theme_var.get() else "light"
        global THEME
        THEME = THEMES[new]
        self.root.configure(bg=THEME["BG"])
        self._apply_theme()
        # re-theme widgets that don't auto-pick up ttk style changes
        self.canvas.retheme()
        self.chip_view.retheme()
        self._console(self.logbox, THEME["CONSOLE_BG"])
        self._console(self.chip_info, THEME["CONSOLE_BG"])
        self._console(self.detail, THEME["CONSOLE_BG"])
        self._console(self.rawout, THEME["CONSOLE_BG"])
        self._console(self.lib_ident, THEME["CONSOLE_BG"])
        self._console(self.prod_preview, THEME["CONSOLE_BG"])

    # ------------------------------------------------------------------
    # Menu bar & About
    # ------------------------------------------------------------------
    def _build_menu(self):
        menubar = tk.Menu(self.root)

        app_menu = tk.Menu(menubar, tearoff=0)
        app_menu.add_command(label="About SmartCart", command=self.show_about)
        app_menu.add_separator()
        app_menu.add_command(label="Exit", command=self.close)
        menubar.add_cascade(label="App", menu=app_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_radiobutton(label="Light theme", variable=self.theme_var,
                                  value=False, command=self._toggle_theme)
        view_menu.add_radiobutton(label="Dark theme", variable=self.theme_var,
                                  value=True, command=self._toggle_theme)
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="GitHub Profile",
                              command=lambda: webbrowser.open("https://github.com/A-z-exe"))
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.configure(menu=menubar)

    def show_about(self):
        P = THEME
        win = tk.Toplevel(self.root)
        win.title("About SmartCart")
        win.configure(bg=P["BG"])
        win.resizable(False, False)
        win.transient(self.root)
        try:
            win.grab_set()
        except Exception:
            pass

        f = ttk.Frame(win, padding=24)
        f.pack(fill=tk.BOTH, expand=True)

        ttk.Label(f, text="SmartCart v3", style="Title.TLabel").pack(anchor="w")
        ttk.Label(f, text="Smart Card Security Testing & Production Suite",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 12))

        ttk.Separator(f, orient="horizontal").pack(fill=tk.X, pady=6)

        rows = [
            ("Developer", "AmirHossein Zarei"),
            ("GitHub", "@A-z-exe"),
            ("Profile", "https://github.com/A-z-exe"),
        ]
        for k, v in rows:
            r = ttk.Frame(f)
            r.pack(fill=tk.X, pady=3)
            ttk.Label(r, text=k + ":", width=12, style="Sub.TLabel",
                      anchor="n").pack(side=tk.LEFT)
            ttk.Label(r, text=v, wraplength=380, justify="left").pack(side=tk.LEFT)

        bio = ("🐍 Python Developer  ·  🔐 Security Enthusiast  ·  🐛 Bug Bounty Hunter\n"
               "Passionate about cybersecurity, privacy tools & automation.\n"
               "Building educational security tools.")
        ttk.Label(f, text=bio, style="Sub.TLabel", justify="left",
                  wraplength=440).pack(anchor="w", pady=(12, 2))

        btns = ttk.Frame(f)
        btns.pack(fill=tk.X, pady=(14, 0))
        ttk.Button(btns, text="Open GitHub Profile", style="Accent.TButton",
                   command=lambda: webbrowser.open("https://github.com/A-z-exe")).pack(side=tk.LEFT)
        ttk.Button(btns, text="Close", command=win.destroy).pack(side=tk.RIGHT)

        # centre over the parent window
        win.update_idletasks()
        try:
            px = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            py = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 2
            win.geometry("+%d+%d" % (max(0, px), max(0, py)))
        except Exception:
            pass

    def _set_status(self, text, tone="idle"):
        """Update the top-right status pill (tone: idle | ok | warn | err)."""
        P = THEME
        colors = {"idle": P["TEXT_DIM"], "ok": P["OK"], "warn": P["WARN"], "err": P["ERR"]}
        dots = {"idle": "○", "ok": "●", "warn": "●", "err": "●"}
        self.status_pill.configure(text="%s %s" % (dots[tone], text),
                                   foreground=colors.get(tone, P["TEXT_DIM"]))

    def _build(self):
        self.theme_var = tk.BooleanVar(value=False)  # False=light, True=dark
        self._apply_theme()
        self._build_menu()

        top = ttk.Frame(self.root, padding=(16, 12))
        top.pack(fill=tk.X)
        ttk.Label(top, text="SmartCart", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(top, text="  v3 · Smart Card Security Testing & Production Suite",
                  style="Sub.TLabel").pack(side=tk.LEFT, padx=10)
        self.status_pill = ttk.Label(top, text="○ idle", style="Status.TLabel")
        self.status_pill.pack(side=tk.RIGHT, padx=(0, 4))
        # theme toggle (light/dark) + about
        ttk.Button(top, text="About", style="Accent.TButton",
                   command=self.show_about).pack(side=tk.RIGHT, padx=(0, 8))
        ttk.Checkbutton(top, text=" Dark theme ", variable=self.theme_var,
                        command=self._toggle_theme, style="TCheckbutton").pack(side=tk.RIGHT, padx=(0, 12))

        body = ttk.Frame(self.root, padding=(14, 4, 14, 14))
        body.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(body, width=300)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        left.pack_propagate(False)

        # status box
        st = ttk.LabelFrame(left, text="1 - Reader / Card status", padding=10)
        st.pack(fill=tk.X)
        self.reader_lbl = ttk.Label(st, text="Reader: scanning...",
                                    style="Status.TLabel", foreground=THEME["WARN"])
        self.reader_lbl.pack(anchor="w")
        self.card_lbl = ttk.Label(st, text="Card: --",
                                  style="Status.TLabel", foreground=THEME["TEXT_DIM"])
        self.card_lbl.pack(anchor="w", pady=(2, 0))
        self.chip_lbl = ttk.Label(st, text="Chip: --", foreground=THEME["TEXT_DIM"],
                                  wraplength=270, justify="left", font=THEME["FONT_SUB"])
        self.chip_lbl.pack(anchor="w", pady=(4, 0))

        # module selector
        md = ttk.LabelFrame(left, text="6 - Card type module", padding=8)
        md.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(md, text="Select target terminal:", style="Sub.TLabel").pack(anchor="w")
        for value, text in self.MODULES:
            ttk.Radiobutton(md, text=text, value=value, variable=self.module,
                            command=self._module_changed).pack(anchor="w", pady=1)

        # chip info
        ci = ttk.LabelFrame(left, text="3 - Chip identification", padding=8)
        ci.pack(fill=tk.X, pady=(10, 0))
        self.atr_lbl = ttk.Label(ci, text="ATR: --", wraplength=270, justify="left", font=("Consolas", 9))
        self.atr_lbl.pack(anchor="w")
        self.proto_lbl = ttk.Label(ci, text="Protocol: --", style="Sub.TLabel")
        self.proto_lbl.pack(anchor="w", pady=(2, 0))

        # log
        lg = ttk.LabelFrame(left, text="Log", padding=6)
        lg.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        self.logbox = self._console(scrolledtext.ScrolledText(lg, height=8))
        self.logbox.pack(fill=tk.BOTH, expand=True)
        self._attach_copy_menu(self.logbox)
        lbtns = ttk.Frame(lg); lbtns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(lbtns, text="Copy log", width=14,
                   command=lambda: self._copy_from(self.logbox, True)).pack(side=tk.LEFT)
        ttk.Button(lbtns, text="Copy selection", width=14,
                   command=lambda: self._copy_from(self.logbox, False)).pack(side=tk.LEFT, padx=(4, 0))

        # right: notebook
        self.nb = ttk.Notebook(body)
        self.nb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # tab 1: simulator
        sim = ttk.Frame(self.nb, padding=8)
        self.nb.add(sim, text=" Simulator ")
        self.canvas = DeviceCanvas(sim)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        chipf = ttk.LabelFrame(sim, text="Chip module / contact map (C1-C8) - click a pad", padding=4)
        chipf.pack(fill=tk.X, pady=(6, 0))
        self.chip_view = ChipModuleCanvas(chipf)
        self.chip_view.pack(fill=tk.X)
        self.chip_info = self._console(tk.Text(chipf, height=4, wrap="word"))
        self.chip_info.pack(fill=tk.X, pady=(6, 0))
        self.chip_info.bind("<Key>", lambda e: "break")  # read-only, stay 'normal' so bg stays dark
        self.chip_info.insert("1.0", "No card - insert a card to enable the contact map.")
        self.chip_view.info_text = self.chip_info
        ttk.Label(sim, text="The terminal emulates the card's native slot. PIN unlocks chip reading.",
                  style="Sub.TLabel").pack(anchor="w", pady=(4, 0))

        # tab 2: analysis / applets
        an = ttk.Frame(self.nb, padding=8)
        self.nb.add(an, text=" Chip Analysis ")
        ttk.Label(an, text="4 - Discovered applications / chip parts (click to connect)", style="Status.TLabel").pack(anchor="w")
        self.apps_frame = ttk.Frame(an)
        self.apps_frame.pack(fill=tk.X, pady=(8, 4))
        ttk.Label(an, text="5 - Selected section details:", style="Status.TLabel").pack(anchor="w", pady=(6, 0))
        self.detail = self._console(scrolledtext.ScrolledText(an, height=14))
        # read-only but still selectable/copyable (allow Ctrl+C and Ctrl+A only)
        self.detail.bind("<Key>", lambda e: None if ((e.state & 0x4) and e.keysym.lower() in ("c", "a")) else "break")
        self.detail.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self._attach_copy_menu(self.detail)

        # tab 3: tools
        tools = ttk.Frame(self.nb, padding=8)
        self.nb.add(tools, text=" Tools ")
        ttk.Label(tools, text="Raw APDU (read-only recommended)").pack(anchor="w")
        row = ttk.Frame(tools)
        row.pack(fill=tk.X, pady=4)
        self.apdu_var = tk.StringVar(value="00 A4 00 00 02 3F 00")
        ttk.Entry(row, textvariable=self.apdu_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text="Send", command=self._send_raw).pack(side=tk.LEFT, padx=4)
        self.rawout = self._console(scrolledtext.ScrolledText(tools, height=16))
        self.rawout.pack(fill=tk.BOTH, expand=True)

        # tab 3b: card library (1000+ models) - search the catalog
        lib = ttk.Frame(self.nb, padding=8)
        self.nb.add(lib, text=" Card Library ")
        _total = "?"
        if _CARDB is not None:
            try:
                _total = str(len(_CARDB))
            except Exception:
                pass
        ttk.Label(lib, text="Card library - %s models. Search by model, vendor, "
                            "family or ATR prefix (e.g. JCOP, DESFire, 3B81)."
                  % _total, style="Status.TLabel").pack(anchor="w")
        srow = ttk.Frame(lib); srow.pack(fill=tk.X, pady=(6, 4))
        self.lib_var = tk.StringVar(value="")
        ttk.Entry(srow, textvariable=self.lib_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(srow, text=" Search ", command=self._lib_search).pack(side=tk.LEFT, padx=4)
        ttk.Button(srow, text=" Show all ", command=lambda: self._lib_search(all_rows=True)).pack(side=tk.LEFT)
        self.lib_var.trace_add("write", lambda *a: self._lib_search())
        cols = ("model", "vendor", "family", "kind", "confidence")
        self.lib_tree = ttk.Treeview(lib, columns=cols, show="headings", selectmode="browse")
        for c, w in zip(cols, (420, 200, 220, 200, 110)):
            self.lib_tree.heading(c, text=c.title())
            self.lib_tree.column(c, width=w, anchor="w")
        _vsb = ttk.Scrollbar(lib, orient="vertical", command=self.lib_tree.yview)
        self.lib_tree.configure(yscrollcommand=_vsb.set)
        self.lib_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        _vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.lib_result = ttk.Label(lib, text="", style="Sub.TLabel")
        self.lib_result.pack(anchor="w", pady=(4, 0))

        # ---- search-by-inserted-card block (uses current ATR + discovered AIDs)
        if self.atr:
            pass  # refreshed on card insert via _lib_identify()
        libid = ttk.LabelFrame(lib, text="Identify inserted card", padding=8)
        libid.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self.lib_ident = self._console(scrolledtext.ScrolledText(libid, height=8))
        self.lib_ident.pack(fill=tk.BOTH, expand=True)
        self.lib_ident.bind("<Key>", lambda e: "break")  # read-only, stay 'normal'
        self._attach_copy_menu(self.lib_ident)
        self.lib_ident.insert("1.0", "Insert a card - matches appear here.\n")

        # tab 4: write (only for cards the user owns / blank programmable cards)
        wr = ttk.Frame(self.nb, padding=8)
        self.nb.add(wr, text=" Write ")
        ttk.Label(wr, text="Only for blank / programmable cards you own. Issued fuel/bank cards reject writes (6982).",
                  foreground=THEME["WARN"], wraplength=760, justify="left").pack(anchor="w")

        iso = ttk.LabelFrame(wr, text="ISO 7816 write", padding=8)
        iso.pack(fill=tk.X, pady=(8, 4))
        ir = ttk.Frame(iso); ir.pack(fill=tk.X, pady=2)
        ttk.Label(ir, text="Command:", width=12).pack(side=tk.LEFT)
        self.iso_cmd = tk.StringVar(value="UPDATE BINARY")
        ttk.Combobox(ir, textvariable=self.iso_cmd, state="readonly", width=16,
                     values=["UPDATE BINARY", "WRITE RECORD", "APPEND RECORD"]).pack(side=tk.LEFT)
        ttk.Label(ir, text="P1:", width=4).pack(side=tk.LEFT, padx=(10, 0))
        self.iso_p1 = ttk.Entry(ir, width=4); self.iso_p1.pack(side=tk.LEFT); self.iso_p1.insert(0, "00")
        ttk.Label(ir, text="P2:", width=4).pack(side=tk.LEFT, padx=(6, 0))
        self.iso_p2 = ttk.Entry(ir, width=4); self.iso_p2.pack(side=tk.LEFT); self.iso_p2.insert(0, "00")
        ir2 = ttk.Frame(iso); ir2.pack(fill=tk.X, pady=2)
        ttk.Label(ir2, text="Data (hex):", width=12).pack(side=tk.LEFT)
        self.iso_data = ttk.Entry(ir2); self.iso_data.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.iso_data.insert(0, "00 11 22 33")
        ttk.Button(ir2, text="Write", command=self._write_iso).pack(side=tk.LEFT, padx=4)

        mf = ttk.LabelFrame(wr, text="MIFARE Classic write (needs known key)", padding=8)
        mf.pack(fill=tk.X, pady=(8, 4))
        mr = ttk.Frame(mf); mr.pack(fill=tk.X, pady=2)
        ttk.Label(mr, text="Key (12 hex):", width=14).pack(side=tk.LEFT)
        self.wr_key = ttk.Entry(mr, width=18); self.wr_key.pack(side=tk.LEFT); self.wr_key.insert(0, "FFFFFFFFFFFF")
        ttk.Label(mr, text="Block:", width=6).pack(side=tk.LEFT, padx=(10, 0))
        self.wr_block = ttk.Entry(mr, width=5); self.wr_block.pack(side=tk.LEFT); self.wr_block.insert(0, "4")
        ttk.Label(mr, text="Key type:", width=8).pack(side=tk.LEFT, padx=(10, 0))
        self.wr_keytype = tk.StringVar(value="A")
        ttk.Combobox(mr, textvariable=self.wr_keytype, state="readonly", width=3,
                     values=["A", "B"]).pack(side=tk.LEFT)
        mr2 = ttk.Frame(mf); mr2.pack(fill=tk.X, pady=2)
        ttk.Label(mr2, text="Data (32 hex):", width=14).pack(side=tk.LEFT)
        self.wr_data = ttk.Entry(mr2); self.wr_data.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.wr_data.insert(0, "00" * 16)
        mr3 = ttk.Frame(mf); mr3.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(mr3, text="Load key", command=self._mifare_load_key_write).pack(side=tk.LEFT, padx=2)
        ttk.Button(mr3, text="Authenticate", command=self._mifare_auth_write).pack(side=tk.LEFT, padx=2)
        ttk.Button(mr3, text="Write block", command=self._mifare_write_block).pack(side=tk.LEFT, padx=2)
        ttk.Label(mf, text="Hint: load key -> authenticate block -> write block. Block 0 and sector trailers are risky.",
                  style="Sub.TLabel").pack(anchor="w", pady=(4, 0))

        # Format (erase / factory reset) section
        fmt = ttk.LabelFrame(wr, text="Format card (erase / reset to blank)", padding=8)
        fmt.pack(fill=tk.X, pady=(8, 4))
        fr = ttk.Frame(fmt); fr.pack(fill=tk.X, pady=2)
        ttk.Label(fr, text="Format type:", width=14).pack(side=tk.LEFT)
        self.fmt_type = tk.StringVar(value="MIFARE zero-fill")
        ttk.Combobox(fr, textvariable=self.fmt_type, state="readonly", width=20,
                     values=["MIFARE zero-fill", "SLE4442/4428 reset",
                             "ISO/PBOC file zero-fill", "PBOC e-purse init"]).pack(side=tk.LEFT)
        fr2 = ttk.Frame(fmt); fr2.pack(fill=tk.X, pady=2)
        ttk.Label(fr2, text="Key / PSC:", width=14).pack(side=tk.LEFT)
        self.fmt_key = ttk.Entry(fr2, width=18); self.fmt_key.pack(side=tk.LEFT)
        self.fmt_key.insert(0, "FFFFFFFFFFFF")
        ttk.Label(fr2, text="From blk:", width=10).pack(side=tk.LEFT, padx=(10, 0))
        self.fmt_from = ttk.Entry(fr2, width=5); self.fmt_from.pack(side=tk.LEFT); self.fmt_from.insert(0, "4")
        ttk.Label(fr2, text="To blk:", width=7).pack(side=tk.LEFT, padx=(10, 0))
        self.fmt_to = ttk.Entry(fr2, width=5); self.fmt_to.pack(side=tk.LEFT); self.fmt_to.insert(0, "4")
        ttk.Label(fr2, text="File (hex):", width=10).pack(side=tk.LEFT, padx=(10, 0))
        self.fmt_file = ttk.Entry(fr2, width=8); self.fmt_file.pack(side=tk.LEFT); self.fmt_file.insert(0, "3F00")
        ttk.Label(fr2, text="E-purse init (8 hex):", width=20).pack(side=tk.LEFT, padx=(10, 0))
        self.fmt_init = ttk.Entry(fr2, width=10); self.fmt_init.pack(side=tk.LEFT)
        self.fmt_init.insert(0, "00000000")
        fr3 = ttk.Frame(fmt); fr3.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(fr3, text="Run format", command=self._run_format).pack(side=tk.LEFT, padx=2)
        ttk.Label(fmt, text="MIFARE zero-fills blocks with 00. SLE resets PSC + zero-fills memory. "
                             "ISO/PBOC SELECTs the file then zero-fills it. PBOC e-purse init "
                             "(80 5C) only succeeds with issuer keys / SAM.",
                   style="Sub.TLabel", wraplength=720, justify="left").pack(anchor="w", pady=(4, 0))

        self.write_out = self._console(scrolledtext.ScrolledText(wr, height=10))
        self.write_out.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        # tab 5: production order (spec sheet for a card batch)
        if _CARDPROD is not None:
            self._build_prod_tab()

        # bottom buttons
        bar = ttk.Frame(self.root, padding=(14, 0, 14, 14))
        bar.pack(fill=tk.X)
        ttk.Button(bar, text="Refresh reader", command=self._refresh_reader).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Analyse card", command=self.analyse_card).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Identify chip", command=self.identify_chip).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Enter PIN", command=self.pin_dialog).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Copy log", command=lambda: self._copy_from(self.logbox, True)).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Clear log", command=self._clear_log).pack(side=tk.LEFT, padx=2)

    def log(self, msg):
        self.logbox.insert(tk.END, "[%s] %s\n" % (now(), msg))
        self.logbox.see(tk.END)

    def _clear_log(self):
        self.logbox.delete("1.0", tk.END)

    def _attach_copy_menu(self, widget):
        menu = tk.Menu(widget, tearoff=0)
        menu.add_command(label="Copy selection", command=lambda: self._copy_from(widget, False))
        menu.add_command(label="Copy all", command=lambda: self._copy_from(widget, True))
        widget.bind("<Button-3>", lambda e: (menu.tk_popup(e.x_root, e.y_root), menu.grab_release()))
        return menu

    def _copy_from(self, widget, all_text):
        try:
            txt = widget.get("1.0", tk.END) if all_text else widget.selection_get()
        except tk.TclError:
            txt = widget.get("1.0", tk.END)
        if txt and txt.strip():
            self.root.clipboard_clear()
            self.root.clipboard_append(txt)
            self.root.update()
            self.log("Copied to clipboard.")

    def _detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", tk.END)
        self.detail.insert("1.0", text)

    # ---------------- reader / card ----------------
    def _readers(self):
        if not HAS_PYSCARD:
            return []
        try:
            return list(readers())
        except Exception:
            return []

    def _refresh_reader(self):
        P = THEME
        if not HAS_PYSCARD:
            self.reader_lbl.configure(text="Reader: pyscard missing", foreground=P["ERR"])
            self._set_status("pyscard missing", "err")
            return
        rl = self._readers()
        if not rl:
            self.reader_lbl.configure(text="Reader: NOT FOUND", foreground=P["ERR"])
            self.card_lbl.configure(text="Card: no reader", foreground=P["ERR"])
            self.reader = None
            self._set_status("no reader", "err")
            return
        chosen = None
        for r in rl:
            if "ACR" in str(r).upper():
                chosen = r
                break
        self.reader = chosen or rl[0]
        self.reader_lbl.configure(text="Reader: %s" % self.reader, foreground=P["OK"])
        self._set_status("reader ready", "ok")
        self.log("Reader detected: %s" % self.reader)
        if self.monitor is None:
            try:
                self.monitor = CardMonitor()
                self.observer = CardEvents(self)
                self.monitor.addObserver(self.observer)
                self.log("Card monitor started.")
            except Exception as e:
                self.log("Monitor error: %s" % e)

    def _open(self):
        if self.reader is None:
            raise RuntimeError("No reader")
        c = self.reader.createConnection()
        c.connect()
        return c

    def _poll(self):
        try:
            while True:
                item = self.uiq.get_nowait()
                if item[0] == "card_event":
                    added, removed = item[1], item[2]
                    if added:
                        self._on_insert()
                    if removed:
                        self._on_remove()
        except queue.Empty:
            pass
        except Exception:
            pass
        self.root.after(250, self._poll)

    def _on_insert(self):
        P = THEME
        self.card_present = True
        self.pin_ok = False
        self.pin_required = False
        self.pin_blocked = False
        self.card_lbl.configure(text="Card: INSERTED", foreground=P["OK"])
        self._set_status("card in reader", "ok")
        self.log("Card inserted.")
        self.nb.select(0)
        self.canvas.animate_insert(done=lambda: self.analyse_card())
        # read ATR immediately (fresh handle: an old one may be stale/reset)
        try:
            c = self._reconnect(self.conn)  # also refreshes self.atr
            self.atr_lbl.configure(text="ATR: " + self.atr)
            self.proto_lbl.configure(text="Protocol: T=0" if HAS_PYSCARD else "Protocol: --")
            lib = carddb_match_lines(self.atr)
            self.chip_lbl.configure(
                text="Chip: %s\n%s" % (guess_chip(self.atr),
                                      lib[0] if lib else "not in catalog"),
                foreground=THEME["OK"])
            self._lib_identify()
            self.chip_view.set_card(self.atr, True)
        except Exception as e:
            self.log("ATR read failed: %s" % e)

    def _on_remove(self):
        P = THEME
        self.card_present = False
        self.card_lbl.configure(text="Card: REMOVED", foreground=P["TEXT_DIM"])
        self._set_status("no card", "idle")
        self.log("Card removed.")
        try:
            if self.conn is not None:
                self.conn.disconnect()
        except Exception:
            pass
        self.conn = None
        self.apps = []
        self.selected_app = None
        self.pin_ok = False
        self.pin_required = False
        self.pin_blocked = False
        self.canvas.card_at = 0.0
        self.canvas.draw()
        self.chip_view.set_card("", False)
        self._lib_identify()
        for w in list(self.apps_frame.children.values()):
            w.destroy()
        self._detail("Card removed - no data.")

    # ---------------- APDU helpers (no-Le workaround) ----------------
    def _send(self, c, apdu):
        """Transmit one APDU, chasing 61xx with GET RESPONSE."""
        data, sw1, sw2 = c.transmit(list(apdu))
        if sw1 == 0x61 and sw2 and sw2 > 0:
            d2, s1, s2 = c.transmit([0x00, 0xC0, 0x00, 0x00, sw2])
            data, sw1, sw2 = d2, s1, s2
        return data, sw1, sw2

    @staticmethod
    def _is_card_reset(exc):
        """True when PC/SC reports the card was reset (share state stale)."""
        s = str(exc).lower()
        return ("has been reset" in s or "0x80100068" in s
                or "reset card" in s)

    def _reconnect(self, old=None):
        """Recover from SCARD_W_RESET_CARD: drop the stale handle, reopen.

        A reset (reader power cycle, idle timeout, reinsert, driver reset)
        invalidates the shared card handle; every later transmit fails with
        SCARD_W_RESET_CARD (0x80100068) until a fresh connection is made."""
        try:
            if old is not None:
                old.disconnect()
        except Exception:
            pass
        self.conn = None
        try:
            c = self._open()
            self.atr = toHexString(c.getATR())
            self.conn = c
            self.card_present = True
            self.atr_lbl.configure(text="ATR: " + self.atr)
            self._set_status("card in reader", "ok")
            return c
        except Exception as e:
            self.card_present = False
            self._set_status("card reset - reinsert", "warn")
            raise RuntimeError(
                "Card was reset or removed. Reinsert the card and run the "
                "analysis again. (%s)" % e)

    def _tx(self, apdu, label=""):
        """Send an APDU as-is; retry once after a card reset."""
        c = self.conn or self._open()
        self.conn = c
        try:
            data, sw1, sw2 = self._send(c, apdu)
        except Exception as e:
            if not self._is_card_reset(e):
                raise
            self.log("%s: card was reset - reconnecting and retrying."
                     % (label or "APDU"))
            c = self._reconnect(c)
            data, sw1, sw2 = self._send(c, apdu)
        name = sw_name(sw1, sw2)
        line = "%s %s -> SW=%02X%02X (%s) DATA=%s" % (
            label, toHexString(list(apdu)), sw1, sw2, name,
            toHexString(list(data)))
        self.log(line)
        return bytes(data), sw1, sw2

    def _select(self, aid, label="SELECT"):
        # case-3: no trailing Le, fixes ACR38 case-4 bug on this Windows
        apdu = [0x00, 0xA4, 0x04, 0x00, len(aid)] + list(aid)
        return self._tx(apdu, label)

    def _is_fuel_pboc(self):
        """True for the Iranian PBOC fuel-card family seen in the field.

        Its applets are ASCII-named and its VERIFY command is non-EMV: P2=00
        is accepted, but an 8-byte ISO 9564 block is rejected with 6700 and
        only a short (4-byte) password is accepted. The retry counter is
        small, so this family must be treated as read-only by default."""
        atr = (self.atr or "").replace(" ", "").upper()
        if atr.startswith("3B7C1800008688"):
            return True
        names = " ".join(n for n, _l, _a in (self.apps or [])).lower()
        return "for fuel" in names or "fuel card" in names

    def _analyse(self):
        """Read MF, PSE and PBOC records."""
        if not self.card_present and not self.conn:
            try:
                self.conn = self._open()
                self.card_present = True
            except Exception as e:
                messagebox.showwarning("No card", "No card in reader:\n%s" % e)
                return []
        # SELECT MF without Le
        self._tx([0x00, 0xA4, 0x00, 0x00, 0x02, 0x3F, 0x00], "SELECT MF")
        pse = b"1PAY.SYS.DDF01"
        data, s1, s2 = self._select(pse, "SELECT PSE")
        found = []
        if s1 in (0x90, 0x61):
            for rec in range(1, 11):
                d, a, b = self._tx([0x00, 0xB2, rec, 0x0C, 0x00], "READ REC %d" % rec)
                if a != 0x90 or not d:
                    break
                aid = tlv_find(d, 0x4F)
                lab = tlv_find(d, 0x50)
                if aid:
                    name = ascii_str(aid).strip()
                    label = ascii_str(lab).strip() if lab else ""
                    found.append((name, label, aid))
        self.apps = found
        return found

    def analyse_card(self):
        try:
            self.log("=== Card analysis started ===")
            apps = self._analyse()
            # Identify after discovery so the AIDs (the strongest signal) are used.
            if _CARDB is not None and self.atr:
                aids = [aid for _n, _l, aid in apps]
                top = carddb_match_lines(self.atr, aids)
                if top:
                    self.log("Card library: " + top[0])
            for w in list(self.apps_frame.children.values()):
                w.destroy()
            if not apps:
                # Deactivated / blacklisted cards answer 6A81 to file operations
                # and 93xx to vendor GET DATA (80 CA ...).
                d, b1, b2 = self._tx([0x80, 0xCA, 0x00, 0x42, 0x00], "Block check (80 CA)")
                if b1 == 0x93:
                    ttk.Label(self.apps_frame, text="CARD DEACTIVATED / OUT OF SERVICE (93%02X)" % b2,
                              foreground=THEME["ERR"], style="Status.TLabel").pack(anchor="w")
                    self._detail(
                        "CARD DEACTIVATED / OUT OF SERVICE\n\n"
                        "The chip is alive (valid ATR, same family as the fuel card) but the\n"
                        "issuer has blocked this card.\n\n"
                        "  SELECT / READ / VERIFY / BALANCE -> 6A81 (function not supported)\n"
                        "  Vendor GET DATA (80 CA)         -> 93%02X (blocked state)\n"
                        "  DESFire native commands         -> 6D00\n\n"
                        "Only the issuer can reactivate or reissue it. Nothing can be written\n"
                        "or restored from this side.\n" % b2)
                    self.log("*** CARD BLOCKED / OUT OF SERVICE (SW=93%02X) ***" % b2)
                    self.nb.select(1)
                    return
                ttk.Label(self.apps_frame, text="No PBOC applications found - running non-standard chip identification...",
                          foreground=THEME["WARN"]).pack(anchor="w")
                self.root.after(300, self.identify_chip)
            for name, label, aid in apps:
                b = ttk.Button(self.apps_frame, text="%s  [%s]" % (name, label or "no label"),
                               style="Card.TButton", command=lambda n=name, l=label, a=aid: self._open_app(n, l, a))
                b.pack(fill=tk.X, pady=2)
            # GET DATA overview
            lines = ["Applications: %d" % len(apps), ""]
            for name, label, aid in apps:
                lines.append("  - %s | %s | AID=%s" % (name, label, toHexString(list(aid))))
            lines += ["", "GET DATA (CLA=00) -> 6E00 : CLA not supported.",
                      "Protected fields require CLA=80 + SAM/terminal authentication (not available)."]
            if self._is_fuel_pboc():
                lines += ["", "NOTE - PBOC fuel card detected (read-only mode recommended).",
                          "  Applets: ASCII DF names discovered through the PSE.",
                          "  VERIFY: P2=00 only; an 8-byte ISO PIN block -> 6700 (wrong length).",
                          "  A blocked PIN answers 6983. The retry counter is small, so",
                          "  do not brute-force; use the 'Enter PIN' button only with the",
                          "  exact PIN and data format supplied by the issuer."]
                self.log("Fuel PBOC card: read-only mode recommended; VERIFY can block the PIN.")
            self._detail("\n".join(lines))
            self.nb.select(1)
            self.log("=== Card analysis finished ===")
            if apps and self.pin_required:
                self._maybe_pin()
        except Exception as e:
            self.log("Analysis error: %s\n%s" % (e, traceback.format_exc()))
            messagebox.showerror("Analysis", str(e))

    # ---------------- non-standard chip identification ----------------
    def identify_chip(self):
        """Identify cards that do not expose a standard ISO filesystem."""
        try:
            if self.conn is None:
                self.conn = self._open()
        except Exception as e:
            messagebox.showwarning("Chip ID", "No card / connection: %s" % e)
            return
        lines = ["=== NON-STANDARD CHIP IDENTIFICATION ===",
                 "ATR      : %s" % self.atr,
                 "ATR hint : %s" % guess_chip(self.atr)]
        _m = carddb_match_lines(self.atr)
        if _m:
            lines.append("Card library (1000+ models):")
            lines += ["  " + x for x in _m]
        info = parse_atr(self.atr)
        if info:
            lines += [
                "ATR parse: TS=%02X T0=%02X Y1=%X K=%d T=%d TCK=%s" % (
                    info["TS"], info["T0"], info["Y1"], info["K"], info["T"],
                    ("%02X" % info["TCK"]) if info["TCK"] is not None else "-"),
                "Interface: %s" % (", ".join("%s=%02X" % kv for kv in info["iface"].items()) or "-"),
                "Historical: %s | %s" % (toHexString(list(info["hist"])), ascii_str(info["hist"])),
            ]
        lines.append("")

        # DESFire native command family (CLA=90)
        d, s1, s2 = self._tx([0x90, 0xAF, 0x00, 0x00, 0x00], "DESFire GetVersion")
        if s1 == 0x90:
            lines += ["DESFire native : YES - GetVersion 9000",
                      "  version/UID : %s" % toHexString(list(d))]
        else:
            lines.append("DESFire native : no (SW=%02X%02X)" % (s1, s2))
        d, s1, s2 = self._tx([0x90, 0xAA, 0x00, 0x00, 0x00], "DESFire GetAppIDs")
        if s1 == 0x90:
            lines.append("DESFire AIDs   : %s" % toHexString(list(d)))
        lines.append("")

        # MIFARE Classic via reader pseudo-commands (default key)
        d, s1, s2 = self._tx([0xFF, 0x82, 0x00, 0x00, 0x06,
                              0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF], "Mifare LoadKey")
        if s1 == 0x90:
            d, s1, s2 = self._tx([0xFF, 0x86, 0x00, 0x00, 0x05, 0x01, 0x00, 0x00, 0x60, 0x00],
                                 "Mifare Auth blk0")
            if s1 == 0x90:
                d, s1, s2 = self._tx([0xFF, 0xB0, 0x00, 0x00, 0x10], "Mifare Read blk0")
                lines.append("MIFARE Classic : YES - default key OK, block0=%s" % toHexString(list(d)))
            else:
                lines.append("MIFARE Classic : key loaded, auth failed (SW=%02X%02X)" % (s1, s2))
        else:
            lines.append("MIFARE Classic : not available (LoadKey SW=%02X%02X)" % (s1, s2))
        lines.append("")

        # UID retrieval
        d, s1, s2 = self._tx([0xFF, 0xCA, 0x00, 0x00, 0x00], "UID (FF CA)")
        if not (s1 == 0x90 and d):
            d, s1, s2 = self._tx([0x00, 0xCA, 0x00, 0x00, 0x00], "UID (00 CA)")
        if s1 == 0x90 and d:
            lines.append("UID           : %s" % toHexString(list(d)))
        lines.append("")
        lines.append("Note: proprietary chips may require vendor keys; only family/UID can be determined.")
        self._detail("\n".join(lines))
        self.nb.select(1)
        return lines

    # ---------------- card library (1000+ models) -------------------------
    def _lib_identify(self):
        """Fill the 'Card Library' identify pane from the current ATR + AIDs."""
        try:
            box = self.lib_ident
        except Exception:
            return
        box.delete("1.0", tk.END)
        if _CARDB is None:
            box.insert("1.0", "carddb library not loaded (catalog.json missing).\n")
            return
        aids = []
        try:
            for _n, _l, a in (self.apps or []):
                aids.append(toHexString(list(a)))
        except Exception:
            pass
        if self.atr:
            box.insert("1.0", "ATR: %s\n" % self.atr)
            box.insert(tk.END, "Best match: %s\n" % (guess_chip(self.atr)))
            matches = []
            try:
                matches = _CARDB.identify(self.atr, aids=aids)
            except Exception as e:
                box.insert(tk.END, "identify error: %s\n" % e)
            if matches:
                for m in matches:
                    box.insert(tk.END, "\n%3d%%  %s - %s\n" % (m.score, m.family, m.model))
                    box.insert(tk.END, "      vendor=%s kind=%s mem=%s os=%s conf=%s\n"
                               % (m.vendor, m.entry.get("kind", ""),
                                  m.entry.get("memory", ""), m.entry.get("os", ""),
                                  m.entry.get("confidence", "")))
                    box.insert(tk.END, "      evidence: %s\n" % m.evidence)
                    if m.entry.get("notes"):
                        box.insert(tk.END, "      notes: %s\n" % m.entry["notes"])
            else:
                box.insert(tk.END, "\nNo catalog match (proprietary ATR).\n")
        else:
            box.insert("1.0", "Insert a card - matches appear here.\n")

    def _lib_search(self, all_rows=False):
        """Fill the library Treeview from the search box (live)."""
        try:
            tree = self.lib_tree
        except Exception:
            return
        for it in tree.get_children():
            tree.delete(it)
        if _CARDB is None:
            self.lib_result.configure(text="carddb library not loaded.")
            return
        q = (self.lib_var.get() or "").strip()
        rows = []
        try:
            if all_rows or not q:
                rows = list(_CARDB.entries)
            else:
                rows = _CARDB.search(q, limit=500)
        except Exception as e:
            self.lib_result.configure(text="search error: %s" % e)
            return
        for e in rows:
            tree.insert("", tk.END, values=(e.model, e.vendor, e.family,
                                            e.get("kind", ""),
                                            e.get("confidence", "")))
        self.lib_result.configure(
            text="%d models in catalog - showing %d" % (len(_CARDB), len(rows)))

    # ------------------------------------------------ production order tab
    def _build_prod_tab(self):
        """Build the ' Production Order ' notebook tab (spec-sheet generator)."""
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text=" Production Order ")
        ttk.Label(tab, text="Describe a card batch and export a professional "
                            "specification sheet (Markdown / HTML) for a cardhouse or integrator.",
                  style="Status.TLabel").pack(anchor="w")

        grid = ttk.Frame(tab); grid.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        # left: order form
        form = ttk.LabelFrame(grid, text="Order", padding=8)
        form.pack(side=tk.LEFT, fill=tk.Y)
        self.prod_fields = {}

        def _row(parent, label, key, default="", width=40):
            r = ttk.Frame(parent); r.pack(fill=tk.X, pady=2)
            ttk.Label(r, text=label, width=14).pack(side=tk.LEFT)
            v = tk.StringVar(value=default)
            e = ttk.Entry(r, textvariable=v, width=width)
            e.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.prod_fields[key] = v
            return e

        _row(form, "Project:", "project", "")
        _row(form, "Customer:", "customer", "")
        _row(form, "Contact:", "contact", "")
        _row(form, "Document ID:", "document_id", "SPEC-001")

        # chip selection
        chipf = ttk.LabelFrame(form, text="Chip / secure element", padding=6)
        chipf.pack(fill=tk.X, pady=(8, 2))
        fam_row = ttk.Frame(chipf); fam_row.pack(fill=tk.X, pady=2)
        ttk.Label(fam_row, text="Family:", width=14).pack(side=tk.LEFT)
        fam_values = []
        try:
            fam_values = carddb.families() if carddb else []
        except Exception:
            fam_values = []
        self.prod_family = tk.StringVar(value=fam_values[0] if fam_values else "JCOP / SmartMX")
        ttk.Combobox(fam_row, textvariable=self.prod_family, state="readonly",
                     width=24, values=fam_values).pack(side=tk.LEFT)
        _row(chipf, "Vendor:", "chip_vendor", "")
        _row(chipf, "OS:", "chip_os", "")
        _row(chipf, "Memory:", "chip_memory", "64 KB")

        self.prod_batch = tk.StringVar(value="10000")
        br = ttk.Frame(form); br.pack(fill=tk.X, pady=2)
        ttk.Label(br, text="Batch size:", width=14).pack(side=tk.LEFT)
        ttk.Entry(br, textvariable=self.prod_batch, width=14).pack(side=tk.LEFT)

        # certifications
        certf = ttk.LabelFrame(form, text="Certification scope", padding=6)
        certf.pack(fill=tk.X, pady=(8, 2))
        self.prod_certs = {}
        for c in ("PBOC", "EMV L2", "FIPS 140-2", "Common Criteria", "NFC Forum"):
            var = tk.BooleanVar(value=(c in ("PBOC",)))
            self.prod_certs[c] = var
            ttk.Checkbutton(certf, text=c, variable=var).pack(anchor="w")

        # right: applet table + preview
        right = ttk.Frame(grid)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        apf = ttk.LabelFrame(right, text="Applications / applets", padding=6)
        apf.pack(fill=tk.X)
        cols = ("name", "aid", "standard", "version", "size_kb")
        self.prod_tree = ttk.Treeview(apf, columns=cols, show="headings", height=5,
                                      selectmode="browse")
        for c, w, t in zip(cols, (220, 180, 150, 70, 70),
                           ("Applet", "AID", "Standard", "Ver", "KB")):
            self.prod_tree.heading(c, text=t)
            self.prod_tree.column(c, width=w, anchor="w")
        _psb = ttk.Scrollbar(apf, orient="vertical", command=self.prod_tree.yview)
        self.prod_tree.configure(yscrollcommand=_psb.set)
        self.prod_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        _psb.pack(side=tk.RIGHT, fill=tk.Y)
        self.prod_tree.insert("", tk.END, values=("Fuel e-purse (on-line)",
                                                  "A000000333010101",
                                                  "PBOC MR / CN 3.0", "1.1", 32))
        btns = ttk.Frame(apf); btns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(btns, text="Add row", command=self._prod_add_row).pack(side=tk.LEFT)
        ttk.Button(btns, text="Remove", command=self._prod_remove_row).pack(side=tk.LEFT, padx=4)

        pvf = ttk.LabelFrame(right, text="Preview (spec sheet)", padding=6)
        pvf.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self.prod_preview = self._console(scrolledtext.ScrolledText(pvf, height=12))
        self.prod_preview.pack(fill=tk.BOTH, expand=True)
        self.prod_preview.bind("<Key>", lambda e: "break")  # read-only preview
        self._attach_copy_menu(self.prod_preview)
        pbtns = ttk.Frame(pvf); pbtns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(pbtns, text="Generate .md", command=lambda: self._prod_save("md")).pack(side=tk.LEFT)
        ttk.Button(pbtns, text="Generate .html", command=lambda: self._prod_save("html")).pack(side=tk.LEFT, padx=4)
        ttk.Button(pbtns, text="Validate", command=self._prod_validate).pack(side=tk.LEFT)
        self._prod_refresh_preview()

    def _prod_collect(self):
        """Gather the form into a ProductionSpec object."""
        f = self.prod_fields
        applets = []
        for it in self.prod_tree.get_children():
            vals = self.prod_tree.item(it, "values")
            applets.append(_CARDPROD.Applet(
                name=str(vals[0] or "applet"),
                aid=str(vals[1] or ""),
                standard=str(vals[2] or ""),
                version=str(vals[3] or ""),
                size_kb=int(str(vals[4] or 0) or 0),
            ))
        fam = self.prod_family.get()
        certs = [c for c, v in self.prod_certs.items() if v.get()]
        spec = _CARDPROD.ProductionSpec(
            document_id=f["document_id"].get(),
            project=f["project"].get(),
            customer=f["customer"].get(),
            contact=f["contact"].get(),
            chip={"vendor": f["chip_vendor"].get(), "family": fam,
                  "os": f["chip_os"].get(), "memory": f["chip_memory"].get()},
            batch_size=int(self.prod_batch.get() or 0),
            applets=applets,
            certifications=certs,
        )
        return spec

    def _prod_add_row(self):
        self.prod_tree.insert("", tk.END, values=("New applet", "A0000000", "", "", 0))
        self._prod_refresh_preview()

    def _prod_remove_row(self):
        sel = self.prod_tree.selection()
        for it in sel:
            self.prod_tree.delete(it)
        self._prod_refresh_preview()

    def _prod_refresh_preview(self):
        try:
            spec = self._prod_collect()
            self.prod_preview.delete("1.0", tk.END)
            self.prod_preview.insert("1.0", _CARDPROD.to_markdown(spec))
        except Exception as e:
            self.prod_preview.delete("1.0", tk.END)
            self.prod_preview.insert("1.0", "preview error: %s" % e)

    def _prod_validate(self):
        spec = self._prod_collect()
        issues = _CARDPROD.validate(spec)
        if issues:
            messagebox.showwarning("Spec has open issues", "\n".join(issues))
        else:
            messagebox.showinfo("Spec valid", "No blocking issues - ready to quote.")

    def _prod_save(self, fmt):
        import os
        from tkinter import filedialog
        spec = self._prod_collect()
        default = (spec.document_id or "spec") + ("." + fmt if fmt != "html" else ".html")
        path = filedialog.asksaveasfilename(
            defaultextension=("." + fmt if fmt != "html" else ".html"),
            filetypes=[("Markdown", "*.md"), ("HTML", "*.html")],
            initialfile=default)
        if not path:
            return
        _CARDPROD.write_spec(spec, path)
        self.log("Production spec written to %s" % path)
        messagebox.showinfo("Saved", "Spec written to:\n%s" % path)

    def _open_app(self, name, label, aid):
        self.selected_app = (name, label, aid)
        try:
            d, s1, s2 = self._select(aid, "SELECT '%s'" % name)
            txt = ["=== %s ===" % name, "Label: %s" % (label or "-"),
                   "AID: %s" % toHexString(list(aid)),
                   "SW: %02X%02X (%s)" % (s1, s2, sw_name(s1, s2)),
                   "FCI DATA (%d bytes):" % len(d),
                   toHexString(list(d)), ""]
            if d:
                txt += ["Parsed TLV:", self._fmt_tlv(d)]
            if (s1, s2) == (0x69, 0x83):
                self.pin_blocked = True
                txt += ["", "*** PIN / AUTHENTICATION BLOCKED (6983) ***",
                        "The PIN retry counter is exhausted. Only the issuer can",
                        "unblock or reissue this card. Do not send further VERIFY."]
                self._detail("\n".join(txt))
                messagebox.showerror(
                    "PIN blocked",
                    "This card reports 6983 (PIN blocked).\n\n"
                    "VERIFY cannot succeed until the issuer unblocks it.\n"
                    "Only read-only commands will be sent from now on.")
            elif s1 == 0x94:
                txt += ["", "SELECT returned %s." % sw_name(s1, s2),
                        "This applet publishes no ISO PIN reference. A 94xx here",
                        "is NOT a request for a PIN; read-only analysis is safe."]
                self._detail("\n".join(txt))
            elif s1 == 0x69 and s2 in (0x82, 0x85):
                self.pin_required = True
                txt += ["", "*** THIS APPLICATION REQUIRES AUTHENTICATION ***",
                        "The card reported a security condition. Use 'Enter PIN' to unlock."]
                self._detail("\n".join(txt))
                messagebox.showinfo("Password required",
                                    "The selected section has a password.\nIts algorithm/application requires authentication.")
                self.pin_dialog()
            elif s1 == 0x90 or s1 == 0x61:
                txt += ["", "This section is readable without PIN."]
                self._detail("\n".join(txt))
            else:
                txt += ["", "Unexpected response."]
                self._detail("\n".join(txt))
            self._maybe_pin()
        except Exception as e:
            self.log("Open app error: %s" % e)
            messagebox.showerror("Open section", str(e))

    def _fmt_tlv(self, data, depth=0):
        out = []
        for tag, val in parse_tlv(data):
            t = "%04X" % tag if tag > 0xFF else "%02X" % tag
            printable = sum(1 for b in val if 32 <= b <= 126)
            if len(val) >= 3 and printable == len(val):
                line = "%s%s = \"%s\"" % ("  " * depth, t, ascii_str(val))
            else:
                line = "%s%s = %s" % ("  " * depth, t, toHexString(list(val)))
            out.append(line)
            if tag in (0x6F, 0x61, 0xA5, 0xBF0C):
                out.append(self._fmt_tlv(val, depth + 1))
        return "\n".join(out)

    # ---------------- PIN ----------------
    def _close_pin(self, d):
        self.pin_dialog_open = False
        d.destroy()

    def _maybe_pin(self):
        """Open the password box only when the card actually asked for it.

        A 94xx response means "no PIN reference", not "enter a PIN". Auto-
        prompting on every analysed card (especially a fuel card with a tiny
        retry counter) risks locking the PIN, so the user must either click
        'Enter PIN' or trigger a real 6982/6985 security condition."""
        if self.pin_ok or self.pin_blocked or self.pin_dialog_open:
            return
        if not self.pin_required:
            return
        self.root.after(200, self.pin_dialog)

    def pin_dialog(self):
        if self.pin_dialog_open:
            return
        self.pin_dialog_open = True
        self.log("PIN dialog opened (module: %s)." % self.module.get())
        d = tk.Toplevel(self.root)
        d.configure(bg=THEME["BG"])
        d.title("Card PIN / Password - %s" % self.module.get())
        d.geometry("420x330")
        d.transient(self.root)
        d.grab_set()
        d.protocol("WM_DELETE_WINDOW", lambda: self._close_pin(d))
        if not self.card_present:
            ttk.Label(d, text="No card detected. Insert the card, then verify.",
                      foreground=THEME["ERR"], wraplength=360).pack(anchor="w", padx=14, pady=(10, 0))
        ttk.Label(d, text="Enter card PIN", style="Status.TLabel").pack(anchor="w", padx=14, pady=(12, 4))
        row = ttk.Frame(d); row.pack(fill=tk.X, padx=14)
        ttk.Label(row, text="PIN:", width=8).pack(side=tk.LEFT)
        pin = ttk.Entry(row, show="*"); pin.pack(side=tk.LEFT, fill=tk.X, expand=True)
        row2 = ttk.Frame(d); row2.pack(fill=tk.X, padx=14, pady=(6, 0))
        ttk.Label(row2, text="P2:", width=8).pack(side=tk.LEFT)
        p2 = ttk.Entry(row2, width=6); p2.pack(side=tk.LEFT); p2.insert(0, "00")
        fmt = tk.StringVar(value="PBOC")
        ttk.Radiobutton(row2, text="PBOC block", variable=fmt, value="PBOC",
                        command=lambda: refresh_prev()).pack(side=tk.LEFT, padx=4)
        ttk.Radiobutton(row2, text="ASCII", variable=fmt, value="ASCII",
                        command=lambda: refresh_prev()).pack(side=tk.LEFT, padx=4)
        ttk.Radiobutton(row2, text="HEX", variable=fmt, value="HEX",
                        command=lambda: refresh_prev()).pack(side=tk.LEFT)
        prev = ttk.Label(d, text="data: -", style="Status.TLabel")
        prev.pack(anchor="w", padx=14, pady=(6, 0))
        ttk.Label(d, text="Wrong PIN may decrement the retry counter and lock the card.",
                  foreground=THEME["WARN"], wraplength=340).pack(anchor="w", padx=14, pady=8)

        def build_block():
            """Return the VERIFY data field for the selected format."""
            raw = pin.get().strip()
            if not raw:
                raise ValueError("Enter a PIN.")
            if fmt.get() == "PBOC":
                digits = raw.replace(" ", "")
                if not digits.isdigit() or not (4 <= len(digits) <= 12):
                    raise ValueError("PBOC PIN must be 4 to 12 digits.")
                nib = [int(c) for c in digits]
                body = [0x20 | len(nib)]        # format 2 + PIN length
                for i in range(0, len(nib), 2):
                    lo = nib[i + 1] if i + 1 < len(nib) else 0xF
                    body.append((nib[i] << 4) | lo)
                body += [0xFF] * (8 - len(body))  # pad to 8 bytes
                return bytes(body[:8])
            if fmt.get() == "HEX":
                return bytes.fromhex(raw.replace(" ", ""))
            return raw.encode("ascii")

        def refresh_prev():
            try:
                prev.configure(text="data: " + toHexString(list(build_block())))
            except Exception:
                prev.configure(text="data: -")

        pin.bind("<KeyRelease>", lambda e: refresh_prev())

        def do_verify():
            try:
                pb = build_block()
                pv = int(p2.get().strip() or "00", 16)
                apdu = [0x00, 0x20, 0x00, pv, len(pb)] + list(pb)
                data, s1, s2 = self._tx(apdu, "VERIFY PIN")
                kind, title, text = pin_sw_advice(s1, s2)
                if kind == "ok":
                    self.pin_ok = True
                    self.log("PIN OK - chip reading unlocked.")
                    messagebox.showinfo(title, text, parent=d)
                    self._close_pin(d)
                    if self.selected_app:
                        self._open_app(*self.selected_app)
                    return
                if kind == "blocked":
                    # Hard stop: never auto-open this dialog again for this card.
                    self.pin_blocked = True
                    self.log("*** PIN BLOCKED (6983) - no further VERIFY ***")
                    messagebox.showerror(title, text, parent=d)
                    self._close_pin(d)
                    return
                if kind == "unsupported":
                    self.log("VERIFY unsupported on this application (%02X%02X)." % (s1, s2))
                    messagebox.showinfo(title, text, parent=d)
                    return
                if kind == "wrong":
                    messagebox.showwarning(title, text, parent=d)
                    return
                messagebox.showwarning(title, text, parent=d)
            except Exception as e:
                messagebox.showerror("PIN", str(e), parent=d)

        ttk.Button(d, text="Verify", command=do_verify).pack(pady=(0, 12))

    # ---------------- module / tools ----------------
    def _module_changed(self):
        m = self.module.get()
        self.canvas.set_module(m)
        self.log("Module selected: %s" % m)
        if m == "nfc":
            messagebox.showinfo("NFC", "Contactless module selected. This reader is contact-based; "
                                "NFC simulation is visual only.")
        # Password-protected card types: show the PIN box right after selection.
        # The PBOC fuel card is excluded: its VERIFY is non-EMV and has a small
        # retry counter, so it stays manual (use the 'Enter PIN' button).
        if m in ("fuel", "phone", "sim") and not self._is_fuel_pboc():
            self.pin_required = True
            self._maybe_pin()

    # ---------------- write (blank / owned cards only) ----------------
    def _hexval(self, text, name):
        s = (text or "").strip().replace(" ", "").replace(":", "")
        if not s:
            raise ValueError("%s is empty" % name)
        if len(s) % 2:
            raise ValueError("%s must have an even number of hex chars" % name)
        int(s, 16)
        return s.upper()

    def _confirm_write(self, desc):
        if not messagebox.askyesno("Confirm write",
                                   "This will MODIFY card data:\n\n%s\n\nAre you the owner or authorised?" % desc):
            return False
        if not messagebox.askyesno("Final confirmation",
                                   "This operation cannot be undone.\nContinue?", icon="warning"):
            return False
        return True

    def _wlog(self, line):
        self.write_out.insert(tk.END, "[%s] %s\n" % (now(), line))
        self.write_out.see(tk.END)

    def _write_result(self, label, s1, s2, data):
        line = "%s -> SW=%02X%02X (%s) DATA=%s" % (label, s1, s2, sw_name(s1, s2), toHexString(list(data)))
        self._wlog(line)
        if s1 == 0x90 and s2 == 0x00:
            messagebox.showinfo("Write", "Write successful (9000).")
        else:
            messagebox.showwarning("Write", "Card response: %02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))

    def _write_iso(self):
        try:
            cmd = self.iso_cmd.get()
            ins = {"UPDATE BINARY": 0xD6, "WRITE RECORD": 0xD4, "APPEND RECORD": 0xE2}[cmd]
            p1 = int(self.iso_p1.get().strip() or "00", 16)
            p2 = int(self.iso_p2.get().strip() or "00", 16)
            data_hex = self._hexval(self.iso_data.get(), "Data")
            apdu = [0x00, ins, p1, p2, len(data_hex) // 2] + list(bytes.fromhex(data_hex))
            if not self._confirm_write("%s P1=%02X P2=%02X DATA=%s" % (cmd, p1, p2, data_hex)):
                return
            d, s1, s2 = self._tx(apdu, "WRITE " + cmd)
            self._write_result("WRITE " + cmd, s1, s2, d)
        except Exception as e:
            messagebox.showerror("Write", str(e))

    def _mifare_load_key_write(self):
        try:
            key = self._hexval(self.wr_key.get(), "Key")
            if len(key) != 12:
                raise ValueError("Key must be 6 bytes (12 hex chars)")
            apdu = [0xFF, 0x82, 0x00, 0x00, 0x06] + list(bytes.fromhex(key))
            d, s1, s2 = self._tx(apdu, "LoadKey")
            self._write_result("LoadKey", s1, s2, d)
        except Exception as e:
            messagebox.showerror("Write", str(e))

    def _mifare_auth_write(self):
        try:
            block = int(self.wr_block.get().strip() or "0")
            if not (0 <= block <= 255):
                raise ValueError("Block must be 0..255")
            kt = 0x60 if self.wr_keytype.get() == "A" else 0x61
            apdu = [0xFF, 0x86, 0x00, 0x00, 0x05, 0x01, 0x00, block, kt, 0x00]
            d, s1, s2 = self._tx(apdu, "Auth block %d" % block)
            self._write_result("Auth block %d" % block, s1, s2, d)
        except Exception as e:
            messagebox.showerror("Write", str(e))

    def _mifare_write_block(self):
        try:
            block = int(self.wr_block.get().strip() or "0")
            if not (0 <= block <= 255):
                raise ValueError("Block must be 0..255")
            data_hex = self._hexval(self.wr_data.get(), "Data")
            if len(data_hex) != 32:
                raise ValueError("Data must be 16 bytes (32 hex chars)")
            apdu = [0xFF, 0xD6, 0x00, block, 0x10] + list(bytes.fromhex(data_hex))
            if not self._confirm_write("MIFARE block %d DATA=%s" % (block, data_hex)):
                return
            d, s1, s2 = self._tx(apdu, "Write block %d" % block)
            self._write_result("Write block %d" % block, s1, s2, d)
        except Exception as e:
            messagebox.showerror("Write", str(e))

    def _run_format(self):
        """Erase / factory-reset a card. Only meaningful on blank or owned cards."""
        try:
            ftype = self.fmt_type.get()
            if ftype == "MIFARE zero-fill":
                key = self._hexval(self.fmt_key.get(), "Key")
                if len(key) != 12:
                    raise ValueError("Key must be 6 bytes (12 hex chars)")
                b0 = int(self.fmt_from.get().strip() or "0")
                b1 = int(self.fmt_to.get().strip() or "0")
                if not (0 <= b0 <= b1 <= 255):
                    raise ValueError("Block range must be 0..255 with From <= To")
                desc = "MIFARE zero-fill blocks %d..%d (each block -> 16 bytes 00)" % (b0, b1)
                if not self._confirm_write(desc):
                    return
                self._wlog("FORMAT start: " + desc)
                d, s1, s2 = self._tx([0xFF, 0x82, 0x00, 0x00, 0x06] + list(bytes.fromhex(key)),
                                     "Format LoadKey")
                self._wlog("LoadKey -> SW=%02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                if s1 != 0x90:
                    self._wlog("FORMAT aborted: key not accepted")
                    messagebox.showwarning("Format", "Key load failed: %02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                    return
                ok = True
                for b in range(b0, b1 + 1):
                    d, s1, s2 = self._tx([0xFF, 0x86, 0x00, 0x00, 0x05, 0x01, 0x00, b, 0x60, 0x00],
                                         "Auth blk %d" % b)
                    if s1 != 0x90:
                        self._wlog("Auth blk %d -> SW=%02X%02X, aborting" % (b, s1, s2))
                        ok = False
                        break
                    d, s1, s2 = self._tx([0xFF, 0xD6, 0x00, b, 0x10] + [0x00] * 16, "Zero blk %d" % b)
                    self._wlog("blk %d -> SW=%02X%02X (%s)" % (b, s1, s2, sw_name(s1, s2)))
                    if s1 != 0x90:
                        ok = False
                        break
                self._finish_format(ok, "all blocks zero-filled" if ok else "format not completed")

            elif ftype == "SLE4442/4428 reset":
                psc = self._hexval(self.fmt_key.get(), "PSC")
                if len(psc) != 6:
                    raise ValueError("PSC must be 3 bytes (6 hex chars), e.g. FFFFFF")
                desc = "SLE4442/4428: verify PSC=%s then zero-fill 32 bytes of memory" % psc
                if not self._confirm_write(desc):
                    return
                self._wlog("FORMAT start: " + desc)
                d, s1, s2 = self._tx([0xFF, 0x20, 0x00, 0x00, 0x03] + list(bytes.fromhex(psc)),
                                     "SLE PSC verify")
                self._wlog("PSC verify -> SW=%02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                if s1 != 0x90:
                    self._finish_format(False, "PSC rejected - nothing written")
                    return
                d, s1, s2 = self._tx([0xFF, 0xE4, 0x00, 0x00, 0x20] + [0x00] * 32, "SLE memory zero")
                self._wlog("memory zero -> SW=%02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                self._finish_format(s1 == 0x90, "memory zero-filled" if s1 == 0x90 else "write rejected")

            elif ftype == "ISO/PBOC file zero-fill":
                fid = self._hexval(self.fmt_file.get(), "File")
                desc = "ISO/PBOC: SELECT file %s then zero-fill from offset 0" % fid
                if not self._confirm_write(desc):
                    return
                self._wlog("FORMAT start: " + desc)
                d, s1, s2 = self._tx([0x00, 0xA4, 0x00, 0x00, 0x02] + list(bytes.fromhex(fid)),
                                     "SELECT " + fid)
                self._wlog("SELECT %s -> SW=%02X%02X (%s)" % (fid, s1, s2, sw_name(s1, s2)))
                if s1 != 0x90:
                    self._finish_format(False, "SELECT rejected - nothing written")
                    return
                d, s1, s2 = self._tx([0x00, 0xD6, 0x00, 0x00, 0x10] + [0x00] * 16, "UPDATE BINARY @0")
                self._wlog("UPDATE BINARY @0 -> SW=%02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                self._finish_format(s1 == 0x90, "file zero-filled" if s1 == 0x90 else "write rejected")

            elif ftype == "PBOC e-purse init":
                init = self._hexval(self.fmt_init.get(), "init value")
                if len(init) != 8:
                    raise ValueError("E-purse init value must be 4 bytes (8 hex chars)")
                desc = ("PBOC e-purse init 80 5C 00 02, value=%s\n"
                        "Issuer-keyed: on issued cards this will be rejected (6982 / 6A81)" % init)
                if not self._confirm_write(desc):
                    return
                self._wlog("FORMAT start: " + desc.splitlines()[0])
                d, s1, s2 = self._tx([0x80, 0x5C, 0x00, 0x02, 0x04] + list(bytes.fromhex(init)),
                                     "PBOC e-purse init")
                self._wlog("init -> SW=%02X%02X (%s)" % (s1, s2, sw_name(s1, s2)))
                self._finish_format(s1 == 0x90,
                                    "e-purse initialised" if s1 == 0x90
                                    else "rejected - issuer keys/SAM required")
            else:
                raise ValueError("Unknown format type")
        except Exception as e:
            self._wlog("FORMAT error: %s" % e)
            messagebox.showerror("Format", str(e))

    def _finish_format(self, ok, note):
        self._wlog("FORMAT finished: %s" % note)
        if ok:
            messagebox.showinfo("Format", "Format complete: %s" % note)
        else:
            messagebox.showwarning("Format", "Format did not complete: %s\n"
                                     "(see the log above for SW details)" % note)

    def _send_raw(self):
        try:
            raw = self.apdu_var.get().replace(" ", "").replace(":", "")
            apdu = toBytes(raw)
            data, s1, s2 = self._tx(apdu, "RAW")
            self.rawout.insert(tk.END, "%s -> SW=%02X%02X (%s) DATA=%s\n" % (
                toHexString(apdu), s1, s2, sw_name(s1, s2), toHexString(list(data))))
            self.rawout.see(tk.END)
        except Exception as e:
            messagebox.showerror("APDU", str(e))

    def close(self):
        try:
            if self.monitor and self.observer:
                self.monitor.deleteObserver(self.observer)
        except Exception:
            pass
        try:
            if self.conn:
                self.conn.disconnect()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.15)
    except Exception:
        pass
    SmartCardApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
