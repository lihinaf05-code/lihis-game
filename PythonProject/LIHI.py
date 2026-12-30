"""משחקי כפל וחילוק לילדים בגילאי 7-10  (Python + Tkinter בלבד, בלי התקנות).

הרצה:   python mult_div_game.py
"""
import atexit
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tkinter as tk
import tkinter.font as tkfont
import wave
from math import pi, sin
from pathlib import Path

SAVE = Path.home() / ".mult_div_game.json"
F = "Arial"
TITLE_FONT = "Comic Sans MS"          # פונט הכותרת הראשית (אפשר להחליף ל-"Segoe UI")
INK, YEL = "#1e1b4b", "#fde047"
GREEN, RED, GRAY = "#22c55e", "#ef4444", "#9ca3af"
COLORS = ["#ef4444", "#3b82f6", "#22c55e", "#f59e0b", "#a855f7", "#ec4899"]
PRAISE = ["כל הכבוד! 🌟", "מעולה! 🎉", "אלוף על! 🏆", "יופי! 👏", "וואו! 🚀", "פצצה! 💥"]

# צבע רקע וצבע ראשי לכל חלק במשחק
SEC = {
    "mul": dict(title="✖️ משחקי כפל", color="#2563eb", bg="#d3ecff"),
    "div": dict(title="➗ משחקי חילוק", color="#7c3aed", bg="#e6d9ff"),
    "mix": dict(title="🌈 מיקס כפל וחילוק", color="#ea580c", bg="#ffdcec"),
}

# ---------- תצוגת עברית נכונה ----------
# tkinter לא יודע לסדר נכון משפט שמערבב עברית עם מספרים, תרגילים, אימוג'ים וסימני פיסוק.
# לכן כל משפט מפורק למילים ולקטעים, וכל קטע מוצג בנפרד מימין לשמאל (כמו שקוראים עברית).
NO_BIDI = sys.platform.startswith(("linux", "freebsd"))     # שם tkinter לא מסדר עברית בכלל
PUNCT = set(".,:;!?-()\"'")
_FONTS = {}


def fnt(spec):
    fam, size, *rest = spec
    w = rest[0] if rest else "normal"
    if (fam, size, w) not in _FONTS:
        _FONTS[(fam, size, w)] = tkfont.Font(family=fam, size=size, weight=w)
    return _FONTS[(fam, size, w)]


def is_heb(c):
    return "\u0590" <= c <= "\u05ff"


def is_emoji(c):
    return ord(c) >= 0x2000 or c in "\ufe0f\u200d"


def tokenize(para):
    """מפרק טקסט לקטעים: H=מילה בעברית, L=מספרים/תרגיל, E=אימוג'י, P=פיסוק."""
    toks, i, n, space = [], 0, len(para), False
    while i < n:
        c = para[i]
        if c.isspace():
            space, i = True, i + 1
            continue
        if is_heb(c):
            j = i
            while j < n and (is_heb(para[j]) or (para[j] in "'\"" and j > i and j + 1 < n and is_heb(para[j + 1]))):
                j += 1
            toks.append(["H", para[i:j], space])
        elif is_emoji(c):
            j = i
            while j < n and is_emoji(para[j]):
                j += 1
            toks.append(["E", para[i:j], space])
        elif c in PUNCT and not (c == "?" and i + 1 < n and para[i + 1:].strip()[:1] in ("=", "×", "÷")):
            j = i + 1
            toks.append(["P", c, space])
        else:
            j = i
            while j < n:
                ch = para[j]
                if is_heb(ch) or is_emoji(ch):
                    break
                if ch.isspace():
                    k = j
                    while k < n and para[k].isspace():
                        k += 1
                    if k < n and not is_heb(para[k]) and not is_emoji(para[k]) and (para[k] not in PUNCT or para[k] == "?"):
                        j = k
                        continue
                    break
                if ch in PUNCT and ch != "?":
                    if j > i and not para[j - 1].isspace() and j + 1 < n and para[j + 1].isalnum():
                        j += 1
                        continue
                    break
                j += 1
            toks.append(["L", para[i:j], space])
        space, i = False, j
    return toks


def layout(text, font, maxw=None):
    """מחזיר שורות; כל שורה היא רשימה של (טקסט להצגה, רוחב, רווח לפני). הסדר: הראשון הוא הימני ביותר."""
    sp = font.measure(" ")
    lines = []
    for para in str(text).split("\n"):
        cur, curw = [], 0
        for kind, t, space in tokenize(para):
            d = t[::-1] if (kind == "H" and NO_BIDI) else t
            w = font.measure(d)
            gap = sp if (space and cur) else 0
            if maxw and cur and kind != "P" and curw + gap + w > maxw:
                lines.append(cur)
                cur, curw, gap = [], 0, 0
            cur.append((d, w, gap))
            curw += gap + w
        lines.append(cur)
    return lines


def draw_rtl(c, x, y, text, font, fill, anchor="center", tags=()):
    """כותב טקסט עברית על Canvas בשורה אחת. anchor: center / e (ימין) / w (שמאל)."""
    ln = layout(text, font)[0]
    total = sum(w + g for _, w, g in ln)
    pos = x + total / 2 if anchor == "center" else (x if anchor == "e" else x + total)
    for d, w, g in ln:
        pos -= g
        c.create_text(pos, y, text=d, anchor="e", font=font, fill=fill, tags=tags)
        pos -= w


class RLabel(tk.Frame):
    """תווית עברית שמסדרת נכון משפטים עם מספרים ואימוג'ים, ותומכת בשבירת שורות."""

    def __init__(self, parent, text="", font=(F, 16), fg=INK, bg=None, width=None, lines=None, align="center"):
        super().__init__(parent, bg=bg or parent.cget("bg"))
        self._text, self._fg, self._bg = str(text), fg, bg or parent.cget("bg")
        self.font, self.maxw, self.align = fnt(font), width, align
        if lines and width:                           # אזור בגודל קבוע
            tk.Frame.configure(self, width=width, height=lines * self.font.metrics("linespace") + 4)
            self.pack_propagate(False)
        self._render()

    def _render(self):
        for w in self.winfo_children():
            w.destroy()
        for ln in layout(self._text, self.font, self.maxw):
            fr = tk.Frame(self, bg=self._bg)
            fr.pack(anchor="e" if self.align == "e" else "center")
            if not ln:
                tk.Label(fr, text=" ", font=self.font, bg=self._bg, bd=0, padx=0, pady=0).pack()
            for d, _, gap in ln:
                tk.Label(fr, text=d, font=self.font, fg=self._fg, bg=self._bg, bd=0, padx=0, pady=0
                         ).pack(side="right", padx=(0, gap))

    def config(self, **kw):
        redraw = False
        if "text" in kw:
            self._text, redraw = str(kw.pop("text")), True
        if "fg" in kw:
            self._fg, redraw = kw.pop("fg"), True
        if kw:
            tk.Frame.configure(self, **kw)
        if redraw:
            self._render()

    configure = config

    def cget(self, key):
        return self._text if key == "text" else self._fg if key == "fg" else tk.Frame.cget(self, key)


# ----------------------------- כלי עזר -----------------------------
def shade(h, f):
    """הכהיה (f<1) או הבהרה (f>1) של צבע."""
    c = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    c = [int(v * f) if f <= 1 else min(255, int(v + (255 - v) * (f - 1))) for v in c]
    return "#%02x%02x%02x" % tuple(c)


def mixc(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def rrect(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def choices_for(ans, a=None, b=None):
    """ארבע תשובות שונות וחיוביות, אחת מהן נכונה."""
    pool = []
    if a is not None:                      # כפל: תשובות שנראות הגיוניות (שכנות בלוח הכפל)
        pool = [(a + 1) * b, (a - 1) * b, a * (b + 1), a * (b - 1)]
    pool += [ans + k for k in (-10, -5, -3, -2, -1, 1, 2, 3, 5, 10)]
    random.shuffle(pool)
    opts = [ans]
    for v in pool:
        if v > 0 and v not in opts:
            opts.append(v)
        if len(opts) == 4:
            break
    random.shuffle(opts)
    return opts


# ----------------------------- צלילים -----------------------------
class Sound:
    """צלילים שנוצרים בקוד (קבצי WAV זמניים). בלי ספריות ובלי קבצים להורדה."""
    muted, files = False, {}
    SPECS = {
        "click": [(660, .05)], "flip": [(440, .08)], "step": [(600, .06), (820, .1)],
        "ok": [(523, .1), (659, .1), (784, .1), (1047, .2)],
        "no": [(260, .15), (200, .25)],
        "lose": [(392, .18), (330, .18), (262, .35)],
        "win": [(523, .12), (659, .12), (784, .12), (1047, .12), (784, .12), (1047, .12), (1319, .3)],
    }

    @classmethod
    def init(cls):
        try:
            d = tempfile.mkdtemp(prefix="multdiv_")
            atexit.register(shutil.rmtree, d, True)
            for name, notes in cls.SPECS.items():
                data = bytearray()
                for f, dur in notes:
                    n = int(22050 * dur)
                    for i in range(n):
                        env = (1 - i / n) ** 1.5
                        data += struct.pack("<h", int(sin(2 * pi * f * i / 22050) * env * 9000))
                path = os.path.join(d, name + ".wav")
                with wave.open(path, "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(22050)
                    w.writeframes(bytes(data))
                cls.files[name] = path
        except Exception:
            cls.files = {}

    @classmethod
    def play(cls, name):
        path = cls.files.get(name)
        if cls.muted or not path:
            return
        try:
            if sys.platform.startswith("win"):
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif sys.platform == "darwin":
                subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                exe = shutil.which("paplay") or shutil.which("aplay")
                if exe:
                    subprocess.Popen([exe, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


# ----------------------------- שמירת כוכבים ושיאים -----------------------------
class Progress:
    def __init__(self):
        self.stars, self.best = 0, {}
        try:
            d = json.loads(SAVE.read_text(encoding="utf-8"))
            s = d.get("stars", 0)
            self.stars = s if isinstance(s, int) and s >= 0 else 0
            b = d.get("best", {})
            if isinstance(b, dict):
                self.best = {k: v for k, v in b.items() if isinstance(v, int) and v >= 0}
        except Exception:
            self.stars, self.best = 0, {}

    def save(self):
        try:
            SAVE.write_text(json.dumps({"stars": self.stars, "best": self.best}), encoding="utf-8")
        except OSError:
            pass

    def add(self, n=1):
        self.stars += n
        self.save()

    def set_best(self, key, score):
        if score > self.best.get(key, 0):
            self.best[key] = score
            self.save()
            return True
        return False


# ----------------------------- הגדרת המשחקים -----------------------------
def M(sec, op, emoji, name, desc, color, howto, **kw):
    d = dict(sec=sec, op=op, emoji=emoji, name=name, title=f"{emoji} {name}", desc=desc,
             color=color, howto=howto, lives=3, qtime=10, input="entry", kind="normal",
             lo=1, hi=10, rounds=10)
    d.update(kw)
    return d


MODES = {
    # ---------------- כפל ----------------
    "m_classic": M("mul", "mul", "✖️", "כפל קלאסי", "מקלידים את התשובה", "#2563eb", [
        "יופיע תרגיל כפל, למשל 6 × 7.",
        "מקלידים את התשובה בתיבה הלבנה ולוחצים Enter, או על הכפתור הירוק.",
        "יש לכם 3 לבבות ❤️. כל טעות לוקחת לב אחד.",
        "פותרים 10 תרגילים כדי לנצח. ככל שעונים מהר יותר מקבלים יותר נקודות!"]),
    "m_choice": M("mul", "mul", "🎯", "בחירה מהירה", "בוחרים מבין 4 תשובות", "#0891b2", [
        "יופיע תרגיל כפל וארבע תשובות צבעוניות.",
        "לוחצים על התשובה הנכונה.",
        "יש לכם 3 לבבות ❤️ ו-8 שניות לכל תרגיל.",
        "פותרים 10 תרגילים כדי לנצח!"], input="choice", qtime=8),
    "m_missing": M("mul", "mul", "🕵️", "המספר החסר", "מוצאים את המספר שנעלם", "#0d9488", [
        "יופיע תרגיל שחסר בו מספר, למשל 6 × ? = 42.",
        "צריך למצוא את המספר שמסתתר מאחורי סימן השאלה.",
        "טיפ: בודקים את התשובה בכפל!",
        "יש 3 לבבות ❤️ ו-10 תרגילים."], kind="missing", qtime=12),
    "m_timed": M("mul", "mul", "⚡", "מרוץ נגד השעון", "60 שניות, כמה שיותר!", "#e11d48", [
        "יש לכם 60 שניות בדיוק.",
        "פותרים כמה שיותר תרגילי כפל.",
        "כל תשובה נכונה היא כוכב ⭐. טעות לוקחת 3 שניות מהשעון.",
        "נסו לשבור את השיא שלכם!"], lives=None, total=60, rounds=None, qtime=None),
    "m_adv": M("mul", "mul", "🏝️", "הרפתקת הג'ונגל", "בורחים מהאריה אל האוצר", "#16a34a", [
        "אתם רצים בג'ונגל, והאריה 🦁 רודף אחריכם!",
        "בכל תרגיל בוחרים תשובה. תשובה נכונה היא צעד קדימה 🏃.",
        "טעות או זמן שנגמר מקרבים את האריה אליכם.",
        "תגיעו לאוצר 💎 לפני שהאריה תופס אתכם!"],
      input="choice", qtime=12, lives=None, rounds=None, adv=("🏃", "🦁", "💎")),
    # ---------------- חילוק ----------------
    "d_classic": M("div", "div", "➗", "חילוק קלאסי", "מקלידים את התשובה", "#7c3aed", [
        "יופיע תרגיל חילוק, למשל 42 ÷ 6.",
        "חילוק הוא ההפך מכפל: כמה פעמים 6 נכנס ב-42? כי 6 × 7 = 42.",
        "מקלידים את התשובה ולוחצים Enter, או על הכפתור הירוק.",
        "יש 3 לבבות ❤️ ו-10 תרגילים. בהצלחה!"], qtime=12),
    "d_share": M("div", "div", "🍬", "חלוקת הממתקים", "מחלקים סוכריות לילדים", "#db2777", [
        "יש ערימת סוכריות וכמה ילדים 🧒.",
        "מחלקים את הסוכריות שווה בשווה, כך שלכל ילד יהיה אותו מספר.",
        "בוחרים כמה סוכריות יקבל כל ילד.",
        "אחרי כל תשובה רואים את החלוקה על המסך!"],
      input="choice", qtime=15, share=True, hi=6),
    "d_missing": M("div", "div", "🕵️", "המספר החסר בחילוק", "מוצאים במה מחלקים", "#0f766e", [
        "יופיע תרגיל חילוק שחסר בו מספר, למשל 24 ÷ ? = 6.",
        "צריך למצוא את המספר שחסר: במה מחלקים?",
        "טיפ: חילוק וכפל הם חברים! אם 24 ÷ 4 = 6 אז 4 × 6 = 24.",
        "יש 3 לבבות ❤️ ו-10 תרגילים."], kind="missing", qtime=15),
    "d_timed": M("div", "div", "⚡", "מרוץ חילוק", "60 שניות, כמה שיותר!", "#dc2626", [
        "יש לכם 60 שניות בדיוק.",
        "פותרים כמה שיותר תרגילי חילוק.",
        "כל תשובה נכונה היא כוכב ⭐. טעות לוקחת 3 שניות מהשעון.",
        "נסו לשבור את השיא שלכם!"], lives=None, total=60, rounds=None, qtime=None),
    "d_adv": M("div", "div", "🐉", "הרפתקת הדרקון", "בורחים מהדרקון אל הטירה", "#d97706", [
        "אתם בורחים מדרקון 🐉 אל הטירה 🏰!",
        "בכל תרגיל חילוק בוחרים תשובה. תשובה נכונה היא צעד קדימה 🏃.",
        "טעות או זמן שנגמר מקרבים את הדרקון אליכם.",
        "תגיעו לטירה לפני שהדרקון תופס אתכם!"],
      input="choice", qtime=15, lives=None, rounds=None, adv=("🏃", "🐉", "🏰")),
    # ---------------- מיקס ----------------
    "x_classic": M("mix", "mix", "🌈", "מיקס קלאסי", "כפל וחילוק בערבוביה", "#ea580c", [
        "יופיעו תרגילי כפל וחילוק בערבוביה.",
        "תסתכלו טוב על הסימן: × הוא כפל, ÷ הוא חילוק.",
        "מקלידים את התשובה ולוחצים Enter.",
        "יש 3 לבבות ❤️ ו-10 תרגילים."], qtime=12),
    "x_timed": M("mix", "mix", "🔥", "מיקס נגד השעון", "האתגר הגדול ביותר", "#be123c", [
        "יש לכם 60 שניות בדיוק.",
        "תרגילי כפל וחילוק מתחלפים. שימו לב לסימן!",
        "כל תשובה נכונה היא כוכב ⭐. טעות לוקחת 3 שניות.",
        "האם תשברו את השיא?"], lives=None, total=60, rounds=None, qtime=None),
}

TRACK_SLOTS, START_SLOT, GOAL_SLOT = 10, 3, 9


# ----------------------------- רכיבים גרפיים -----------------------------
class RBtn(tk.Canvas):
    """כפתור מעוגל עם צל, אפקט ריחוף ולחיצה."""

    def __init__(self, parent, text, command, w=200, h=64, bg="#7c3aed", fg="white", size=18, snd=True):
        super().__init__(parent, width=w, height=h, bg=parent.cget("bg"),
                         highlightthickness=0, cursor="hand2")
        self.cmd, self.on, self.bg, self.snd = command, True, bg, snd
        self.shadow = rrect(self, 4, 9, w - 3, h - 1, 24, fill=shade(bg, .72), outline="")
        self.rect = rrect(self, 3, 3, w - 4, h - 8, 24, fill=bg, outline="")
        self.font, self.fg, self.cx, self.cy = fnt((F, size, "bold")), fg, w / 2, (h - 5) / 2
        draw_rtl(self, self.cx, self.cy, text, self.font, fg, "center", ("t",))
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e=None: self._hover(True))
        self.bind("<Leave>", lambda e=None: self._hover(False))

    def _hover(self, over):
        try:
            self.itemconfig(self.rect, fill=shade(self.bg, 1.12) if over and self.on else self.bg)
        except tk.TclError:
            pass

    def _click(self, e=None):
        if not (self.on and self.cmd):
            return
        if self.snd:
            Sound.play("click")
        self.itemconfig(self.rect, fill=shade(self.bg, .85))
        self.after(60, self._fire)

    def _fire(self):
        if self.winfo_exists() and self.on and self.cmd:
            self.itemconfig(self.rect, fill=self.bg)
            self.cmd()

    def set(self, text=None, bg=None, fg=None):
        if fg:
            self.fg = fg
        if text is not None:
            self.delete("t")
            draw_rtl(self, self.cx, self.cy, text, self.font, self.fg, "center", ("t",))
        elif fg:
            self.itemconfig("t", fill=fg)
        if bg:
            self.bg = bg
            self.itemconfig(self.rect, fill=bg)
            self.itemconfig(self.shadow, fill=shade(bg, .72))


class GameCard(tk.Canvas):
    """כרטיס גדול וצבעוני."""

    def __init__(self, parent, emoji, title, desc, color, command, w=350, h=128):
        super().__init__(parent, width=w, height=h, bg=parent.cget("bg"), highlightthickness=0, cursor="hand2")
        self.color, self.cmd = color, command
        bh = h - 14
        rrect(self, 5, 10, w - 3, h - 4, 30, fill=shade(color, .7), outline="")
        self.body = rrect(self, 3, 3, w - 5, bh, 30, fill=color, outline="")
        self.create_text(w - 52, bh / 2, text=emoji, font=(F, 40))
        draw_rtl(self, w - 100, bh / 2 - 18, title, fnt((F, 19, "bold")), "white", "e")
        draw_rtl(self, w - 100, bh / 2 + 18, desc, fnt((F, 12)), shade(color, 1.85), "e")
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e=None: self._hover(1.1))
        self.bind("<Leave>", lambda e=None: self._hover(1))

    def _hover(self, f):
        try:
            self.itemconfig(self.body, fill=shade(self.color, f))
        except tk.TclError:
            pass

    def _click(self, e=None):
        Sound.play("click")
        self._hover(.85)
        self.after(60, self._fire)

    def _fire(self):
        if self.winfo_exists():
            self.cmd()


class Screen(tk.Frame):
    def __init__(self, app, bg):
        super().__init__(app.root, bg=bg)
        self.app, self.BG, self.alive = app, bg, True

    def destroy(self):
        self.alive = False
        super().destroy()

    def later(self, ms, fn):
        """השהיה בטוחה: לא תרוץ אם המסך כבר נסגר."""
        self.after(ms, lambda: fn() if self.alive else None)

    def topbar(self, title, color):
        bar = tk.Frame(self, bg=self.BG)
        bar.pack(fill="x", padx=20, pady=(10, 0))
        RBtn(bar, "🏠 בית", self.app.home, w=130, h=48, bg=YEL, fg=INK, size=15).pack(side="left")
        RLabel(bar, title, (F, 22, "bold"), shade(color, .75), self.BG).pack(side="right")
        self.stars_lbl = tk.Label(bar, font=(F, 18, "bold"), bg=self.BG, fg=INK)
        self.stars_lbl.pack(side="right", padx=22)
        self.refresh_stars()

    def refresh_stars(self):
        self.stars_lbl.config(text=f"⭐ {self.app.progress.stars}")

    def center(self, w):
        return (w.winfo_rootx() - self.winfo_rootx() + w.winfo_width() // 2,
                w.winfo_rooty() - self.winfo_rooty() + w.winfo_height() // 2)

    def fx(self, x, y, n=10, emoji=("⭐", "✨", "🎉")):
        """פיצוץ אימוג'ים עם כוח משיכה."""
        ps = []
        for _ in range(n):
            lb = tk.Label(self, text=random.choice(emoji), bg=self.BG, font=(F, random.randint(16, 26)))
            lb.place(x=x, y=y)
            ps.append([lb, x, y, random.uniform(-9, 9), random.uniform(-14, -3)])

        def step(k=0):
            for p in ps:
                p[1] += p[3]
                p[2] += p[4]
                p[4] += 1.1
                try:
                    p[0].place(x=p[1], y=p[2])
                except tk.TclError:
                    pass
            if k < 22:
                self.later(40, lambda: step(k + 1))
            else:
                for p in ps:
                    p[0].destroy()

        step()


# ----------------------------- מסך הבית -----------------------------
class Home(Screen):
    def __init__(self, app):
        super().__init__(app, "#c4e9ff")
        head = tk.Canvas(self, width=820, height=200, bg=self.BG, highlightthickness=0)
        head.pack()
        for y in range(200):
            t = y / 199
            head.create_line(0, y, 820, y, fill=mixc("#6d28d9", "#ec4899", t) if t < .75 else mixc("#d946ef", "#f97316", (t - .75) * 4))
        for x, y, e in [(70, 45, "⭐"), (750, 55, "🎈"), (120, 150, "✨"), (710, 145, "🍬"), (410, 12, "✨")]:
            head.create_text(x, y, text=e, font=(F, 28))
        tfont = tkfont.Font(family=TITLE_FONT, size=38, weight="bold")
        words = [("לומדים", "#ffffff"), ("כפל", "#fde047"), ("וחילוק", "#67e8f9")]
        gap = 20
        x = 410 + (sum(tfont.measure(w) for w, _ in words) + gap * (len(words) - 1)) / 2
        for w, col in words:                       # עברית: המילה הראשונה בצד ימין
            draw_rtl(head, x + 2, 83, w, tfont, "#4c1d95", "e")
            draw_rtl(head, x, 80, w, tfont, col, "e")
            x -= tfont.measure(w) + gap
        rrect(head, 300, 140, 520, 184, 22, fill="white", outline="")
        draw_rtl(head, 410, 162, f"⭐ הכוכבים שלי: {app.progress.stars}", fnt((F, 17, "bold")), INK, "center")
        RLabel(self, "בחרו סוג משחק:", (F, 18, "bold"), INK, self.BG).pack(pady=(10, 0))
        for sec, emoji, name, desc in [("mul", "✖️", "משחקי כפל", "5 משחקים, כולל הרפתקה בג'ונגל"),
                                       ("div", "➗", "משחקי חילוק", "5 משחקים, כולל חלוקת ממתקים והרפתקת דרקון"),
                                       ("mix", "🌈", "מיקס כפל וחילוק", "האתגר הגדול: הכול ביחד")]:
            GameCard(self, emoji, name, desc, SEC[sec]["color"], lambda s=sec: app.show(Section, s),
                     w=740, h=122).pack(pady=3)


class Section(Screen):
    def __init__(self, app, sec):
        s = SEC[sec]
        super().__init__(app, s["bg"])
        self.sec = sec
        bar = tk.Frame(self, bg=self.BG)
        bar.pack(fill="x", padx=20, pady=(12, 0))
        RBtn(bar, "🏠 בית", app.home, w=130, h=48, bg=YEL, fg=INK, size=15).pack(side="left")
        RLabel(bar, s["title"], (F, 28, "bold"), shade(s["color"], .75), self.BG).pack(side="right")
        RLabel(self, "בחרו משחק:", (F, 18, "bold"), INK, self.BG).pack(pady=(10, 4))
        grid = tk.Frame(self, bg=self.BG)
        grid.pack(pady=4)
        keys = [k for k, m in MODES.items() if m["sec"] == sec]
        for i, k in enumerate(keys):
            m = MODES[k]
            best = app.progress.best.get(k, 0)
            desc = m["desc"] + (f"   🏆 {best}" if best else "")
            GameCard(grid, m["emoji"], m["name"], desc, m["color"], lambda k=k: app.show(HowTo, k),
                     w=390, h=128).grid(row=i // 2, column=1 - i % 2, padx=4, pady=3)


class HowTo(Screen):
    def __init__(self, app, key):
        m = MODES[key]
        super().__init__(app, SEC[m["sec"]]["bg"])
        col = m["color"]
        RLabel(self, "איך משחקים?", (F, 34, "bold"), shade(col, .75), self.BG).pack(pady=(26, 0))
        RLabel(self, m["title"], (F, 24, "bold"), col, self.BG).pack()
        panel = tk.Frame(self, bg="white", highlightbackground=col, highlightthickness=5)
        panel.pack(padx=45, pady=18, fill="x")
        for i, t in enumerate(m["howto"], 1):
            row = tk.Frame(panel, bg="white")
            row.pack(fill="x", padx=18, pady=9)
            tk.Label(row, text=str(i), font=(F, 22, "bold"), bg=col, fg="white", width=2).pack(side="right")
            RLabel(row, t, (F, 18), INK, "white", width=580, align="e").pack(side="right", padx=12)
        row = tk.Frame(self, bg=self.BG)
        row.pack(pady=10)
        RBtn(row, "מתחילים! 🚀", lambda: app.show(Game, key), w=280, h=80, bg=GREEN, size=26).pack(side="right", padx=10)
        RBtn(row, "⬅ חזרה", lambda: app.show(Section, m["sec"]), w=170, h=80, bg=col, size=20).pack(side="right", padx=10)


# ----------------------------- המשחק עצמו -----------------------------
class Game(Screen):
    def __init__(self, app, key):
        m = MODES[key]
        super().__init__(app, SEC[m["sec"]]["bg"])
        self.key, self.m = key, m
        self.score = self.n = self.solved = self.streak = self.stars_round = 0
        self.lives = m["lives"]
        self.player, self.chaser = START_SLOT, 0
        self.active, self.locked, self.qid = True, False, 0
        self.entry, self.cbtns, self.share, self.vis = None, {}, None, None
        self.time_left = 0
        self.build()
        if m.get("total"):
            self.time_left = m["total"]
            self.global_tick()
        self.next_question()

    # ---------- בניית המסך ----------
    def build(self):
        m, col = self.m, self.m["color"]
        self.topbar(m["title"], col)
        info = tk.Frame(self, bg=self.BG)
        info.pack(fill="x", padx=30, pady=(4, 0))
        self.lives_lbl = tk.Label(info, font=(F, 20), bg=self.BG, fg=RED)
        self.lives_lbl.pack(side="left")
        self.round_lbl = RLabel(info, "", (F, 16, "bold"), INK, self.BG)
        self.round_lbl.pack(side="right")
        self.score_lbl = RLabel(info, "", (F, 16, "bold"), INK, self.BG)
        self.score_lbl.pack(side="right", padx=22)
        if m.get("adv") or m.get("share"):
            self.vis = tk.Canvas(self, width=780, height=130 if m.get("adv") else 212, bg=self.BG, highlightthickness=0)
            self.vis.pack(pady=2)
        card = tk.Frame(self, bg=col)
        card.pack(padx=30, pady=6, fill="x")
        self.timer_lbl = tk.Label(card, font=(F, 15, "bold"), bg=col, fg=YEL)
        self.timer_lbl.pack(pady=(8, 0))
        self.question_lbl = tk.Label(card, font=(F, 44, "bold"), bg=col, fg="white")
        self.question_lbl.pack(pady=4)
        self.input_area = tk.Frame(card, bg=col)
        self.input_area.pack(pady=(0, 14))
        if m["input"] == "entry":
            self.entry = tk.Entry(self.input_area, font=(F, 28), justify="center", width=6, bd=0, relief="flat")
            self.entry.pack(side="right", padx=10, ipady=6)
            self.entry.bind("<Return>", lambda e: self.check_answer())
            self.check_btn = RBtn(self.input_area, "בדיקה ✔", self.check_answer, w=170, h=60, bg=GREEN, size=18)
            self.check_btn.pack(side="left", padx=10)
        self.feedback_lbl = RLabel(self, "", (F, 16, "bold"), INK, self.BG, width=740, lines=3)
        self.feedback_lbl.pack()
        self.end_area = tk.Frame(self, bg=self.BG)
        self.end_area.pack(pady=2)
        self.update_labels()

    def update_labels(self):
        m = self.m
        self.score_lbl.config(text=f"🏅 נקודות: {self.score}")
        if self.lives is not None:
            self.lives_lbl.config(text="❤️" * self.lives + "🖤" * (m["lives"] - self.lives))
        if m.get("rounds"):
            self.round_lbl.config(text=f"תרגיל {min(self.n, m['rounds'])} מתוך {m['rounds']}")
        elif m.get("total"):
            self.round_lbl.config(text=f"פתרתם נכון: {self.solved}")
        elif m.get("adv"):
            self.round_lbl.config(text=f"עוד {max(GOAL_SLOT - self.player, 0)} צעדים לאוצר")

    # ---------- יצירת שאלה ----------
    def gen(self):
        m = self.m
        op = m["op"] if m["op"] != "mix" else random.choice(("mul", "div"))
        self.share = None
        self.opts_ab = None
        if op == "mul":
            a, b = random.randint(m["lo"], m["hi"]), random.randint(m["lo"], m["hi"])
            p = a * b
            self.hint = f"{a} × {b} = {p}"
            if m["kind"] == "missing":
                self.text, self.answer = f"{a} × ? = {p}", b
            else:
                self.text, self.answer = f"{a} × {b} = ?", p
                self.opts_ab = (a, b)
        else:
            d, q = random.randint(2, m["hi"]), random.randint(1, m["hi"])
            dv = d * q
            self.share = (dv, d, q)
            self.hint = f"{dv} ÷ {d} = {q}   כי   {d} × {q} = {dv}"
            if m["kind"] == "missing":
                self.text, self.answer = f"{dv} ÷ ? = {q}", d
            else:
                self.text, self.answer = f"{dv} ÷ {d} = ?", q

    def next_question(self):
        if not self.active:
            return
        m = self.m
        if m.get("rounds") and self.n >= m["rounds"]:
            self.finish(True)
            return
        self.n += 1
        self.gen()
        self.locked = False
        self.question_lbl.config(text=self.text)
        self.feedback_lbl.config(text="")
        if self.entry:
            self.entry.config(state="normal")
            self.entry.delete(0, tk.END)
            self.entry.focus_set()
        else:
            self.show_choices()
        if m.get("adv"):
            self.draw_track()
        if m.get("share"):
            self.draw_share(False)
        self.update_labels()
        if m.get("qtime"):
            self.time_left = m["qtime"]
            self.qid += 1
            self.q_tick(self.qid)

    def show_choices(self):
        for w in self.input_area.winfo_children():
            w.destroy()
        a, b = self.opts_ab if self.opts_ab else (None, None)
        opts = choices_for(self.answer, a, b)
        self.cbtns = {}
        for i, v in enumerate(opts):
            btn = RBtn(self.input_area, str(v), lambda v=v: self.judge(v), w=150, h=68,
                       bg=COLORS[i], size=26, snd=False)
            btn.pack(side="left", padx=6)
            self.cbtns[v] = btn

    # ---------- טיימרים ----------
    def q_tick(self, qid):
        if not self.active or self.locked or qid != self.qid:
            return
        self.timer_lbl.config(text=f"⏱ {self.time_left}")
        if self.time_left <= 0:
            self.wrong(timeout=True)
            return
        self.time_left -= 1
        self.later(1000, lambda: self.q_tick(qid))

    def global_tick(self):
        if not self.active:
            return
        self.timer_lbl.config(text=f"⏱ {max(self.time_left, 0)}")
        if self.time_left <= 0:
            self.finish(True)
            return
        self.time_left -= 1
        self.later(1000, self.global_tick)

    # ---------- בדיקת תשובה ----------
    def check_answer(self):
        if self.locked or not self.active or not self.entry:
            return
        text = self.entry.get().strip()
        if not text.isdigit():
            self.feedback_lbl.config(text="נא להקליד מספר 🔢", fg=RED)
            return
        self.judge(int(text))

    def judge(self, val):
        if self.locked or not self.active:
            return
        self.locked = True
        if val == self.answer:
            self.correct(val)
        else:
            self.wrong(val=val)

    def correct(self, val):
        m = self.m
        self.streak += 1
        self.solved += 1
        qt = m.get("qtime")
        points = 10 + (5 if qt and self.time_left >= qt * 0.6 else 0)
        self.score += points
        self.stars_round += 1
        self.app.progress.add(1)
        self.refresh_stars()
        msg = f"✅ נכון! +{points}   {random.choice(PRAISE)}"
        if self.streak >= 3:
            msg += f"\n🔥 רצף של {self.streak} תשובות נכונות!"
        self.feedback_lbl.config(text=msg, fg="#15803d")
        Sound.play("ok")
        self.fx(*self.center(self.question_lbl), 9)
        if val in self.cbtns:
            self.cbtns[val].set(bg=GREEN)
        if self.entry:
            self.entry.config(state="disabled")
        if m.get("share"):
            self.draw_share(True)
        if m.get("adv"):
            self.player += 1
            self.draw_track()
            self.later(250, lambda: Sound.play("step"))
            self.update_labels()
            if self.player >= GOAL_SLOT:
                self.later(1000, lambda: self.finish(True))
                return
        self.update_labels()
        self.later(450 if m.get("total") else 1300 if m.get("share") else 900, self.next_question)

    def wrong(self, timeout=False, val=None):
        m = self.m
        self.locked = True
        self.streak = 0
        if self.lives is not None:
            self.lives -= 1
        elif m.get("total"):
            self.time_left = max(0, self.time_left - 3)
        elif m.get("adv"):
            self.chaser += 1
        prefix = "⏰ נגמר הזמן!" if timeout else "❌ לא נכון."
        self.feedback_lbl.config(text=f"{prefix}  התשובה היא {self.answer}\n{self.hint}", fg=RED)
        Sound.play("no")
        if val in self.cbtns:
            self.cbtns[val].set(bg=GRAY)
        if self.answer in self.cbtns:
            self.cbtns[self.answer].set(bg=GREEN)
        if self.entry:
            self.entry.config(state="disabled")
        if m.get("share"):
            self.draw_share(True)
        if m.get("adv"):
            self.draw_track()
        self.update_labels()
        if self.lives is not None and self.lives <= 0:
            self.later(1500, lambda: self.finish(False))
            return
        if m.get("adv") and self.chaser >= self.player:
            self.later(1500, lambda: self.finish(False))
            return
        self.later(800 if m.get("total") else 2200 if m.get("share") else 1800, self.next_question)

    # ---------- ציורים ----------
    def draw_track(self):
        c = self.vis
        c.delete("all")
        runner, chaser, goal = self.m["adv"]
        col = self.m["color"]
        xs = [40 + i * 700 / (TRACK_SLOTS - 1) for i in range(TRACK_SLOTS)]
        y = 88
        c.create_line(xs[0], y, xs[-1], y, width=16, fill=shade(col, 1.6), capstyle="round")
        for i, x in enumerate(xs):
            c.create_oval(x - 11, y - 11, x + 11, y + 11, fill="white", outline=col, width=3)
        c.create_text(xs[GOAL_SLOT], y - 34, text=goal, font=(F, 34))
        c.create_text(xs[min(self.chaser, GOAL_SLOT)], y - 34, text=chaser, font=(F, 34))
        c.create_text(xs[min(self.player, GOAL_SLOT)], y - 34, text=runner, font=(F, 34))
        gap = self.player - self.chaser
        draw_rtl(c, 390, 120, f"המרחק מהרודף: {gap} צעדים", fnt((F, 13, "bold")),
                 "#b91c1c" if gap <= 2 else INK, "center")

    def draw_share(self, reveal):
        c = self.vis
        c.delete("all")
        dv, d, q = self.share
        col = self.m["color"]
        draw_rtl(c, 390, 12, f"🍬 {dv} סוכריות מתחלקות שווה בשווה בין {d} ילדים", fnt((F, 14, "bold")), INK, "center")
        cols, sp = min(dv, 16), 20
        x0 = (780 - cols * sp) / 2 + sp / 2
        for i in range(dv):
            r_, cc = divmod(i, cols)
            x, y = x0 + cc * sp, 36 + r_ * sp
            c.create_oval(x - 8, y - 8, x + 8, y + 8, fill=COLORS[i % 6], outline="white", width=2)
        bw = min(130, (760 - (d - 1) * 10) / d)
        bx0 = (780 - (d * bw + (d - 1) * 10)) / 2
        by = 108
        for k in range(d):
            x1 = bx0 + k * (bw + 10)
            rrect(c, x1, by, x1 + bw, by + 98, 16, fill="white", outline=col, width=3)
            c.create_text(x1 + bw / 2, by + 16, text="🧒", font=(F, 18))
            if reveal:
                gw = min(q, 4) * 18
                sx = x1 + bw / 2 - gw / 2 + 9
                for j in range(q):
                    rr, cc = divmod(j, 4)
                    cx, cy = sx + cc * 18, by + 46 + rr * 18
                    c.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill=COLORS[(k + j) % 6], outline="white", width=1)
            else:
                c.create_text(x1 + bw / 2, by + 58, text="?", font=(F, 30, "bold"), fill=col)

    # ---------- סיום ----------
    def finish(self, win):
        if not self.active:
            return
        self.active = self.locked = False
        self.locked = True
        m = self.m
        if self.entry:
            self.entry.config(state="disabled")
            self.check_btn.on = False
        else:
            for w in self.input_area.winfo_children():
                w.destroy()
        self.timer_lbl.config(text="")
        if m.get("adv") and win:
            self.app.progress.add(3)
            self.stars_round += 3
            self.refresh_stars()
        record = self.app.progress.set_best(self.key, self.score)
        if m.get("total"):
            head, emoji = f"⏰ נגמר הזמן! פתרתם נכון {self.solved} תרגילים", "🏁"
        elif m.get("adv"):
            head, emoji = (("🏆 הגעתם ליעד! ניצחתם!", "🏆") if win else ("😱 הרודף תפס אתכם! נסו שוב", "😢"))
        else:
            head, emoji = (("🎉 ניצחתם! סיימתם את כל התרגילים", "🏆") if win else ("💔 נגמרו הלבבות. נסו שוב!", "😢"))
        self.question_lbl.config(text=emoji)
        text = f"{head}\n🏅 נקודות: {self.score}      ⭐ כוכבים שהרווחתם: {self.stars_round}"
        if record and self.score > 0:
            text += "\n🏆 שיא חדש!"
        self.feedback_lbl.config(text=text, fg=INK)
        Sound.play("win" if win else "lose")
        if win:
            self.fx(410, 230, 28, ("🎉", "⭐", "✨", "🎊"))
        RBtn(self.end_area, "🔄 שחקו שוב", lambda: self.app.show(Game, self.key), w=210, h=58, bg=GREEN, size=17).pack(side="right", padx=8)
        RBtn(self.end_area, "⬅ למשחקים", lambda: self.app.show(Section, m["sec"]), w=210, h=58, bg=m["color"], size=17).pack(side="right", padx=8)


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("לומדים כפל וחילוק")
        self.root.geometry("820x740")
        self.root.configure(bg="#c4e9ff")
        self.root.resizable(False, False)
        self.progress, self.cur = Progress(), None
        Sound.init()
        self.mute = tk.Label(self.root, text="🔊", font=(F, 18), bg="white", cursor="hand2", width=3)
        self.mute.bind("<Button-1>", lambda e: self.toggle_mute())
        self.mute.place(x=12, y=688)
        self.home()

    def show(self, cls, *args):
        if self.cur:
            self.cur.destroy()
        self.cur = cls(self, *args)
        self.cur.pack(fill="both", expand=True)
        self.mute.lift()

    def toggle_mute(self):
        Sound.muted = not Sound.muted
        self.mute.config(text="🔇" if Sound.muted else "🔊")
        Sound.play("click")

    def home(self):
        self.show(Home)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()