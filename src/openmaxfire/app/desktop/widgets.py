"""Small shared Tk controls. Only create widgets on Tk's main thread."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def enabled(widget, flag):
    widget.state(["!disabled" if flag else "disabled"])


def has_grab(widget):
    """Include Tcl-owned dropdowns, which Tkinter's grab_current cannot resolve."""
    return bool(widget.tk.call("grab", "current", widget))


def modal_owner(widget):
    """Find the Python dialog behind a grab, including a nested ttk popdown."""
    name = str(widget.tk.call("grab", "current", widget))
    while name:
        try:
            window = widget.nametowidget(name)
        except KeyError:
            # Tk creates internal windows without registering Python widgets.
            pass
        else:
            if isinstance(window, (tk.Toplevel, tk.Tk)):
                return window
        name = name.rpartition(".")[0]
    return None


def popup(parent, title):
    win = tk.Toplevel(parent)
    win.title(title)
    win.transient(parent.winfo_toplevel())
    win.configure(background="white")
    previous = modal_owner(parent)
    win.bind("<Escape>", lambda event: win.destroy() if isinstance(event.widget, tk.Misc)
             and event.widget.winfo_toplevel() == win else None)

    def on_close(event):
        if event.widget is win and previous and previous.winfo_exists() and previous.winfo_viewable():
            previous.grab_set()

    win.bind("<Destroy>", on_close, add="+")
    win.grab_set()
    return win


def _text(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def save_file(parent, filename, value):
    suffix = Path(filename).suffix
    path = filedialog.asksaveasfilename(
        parent=parent, initialfile=filename, defaultextension=suffix,
        filetypes=[(suffix[1:].upper() or "Document", "*" + suffix), ("All files", "*")],
    )
    if not path:
        return False
    try:
        Path(path).write_text(_text(value), encoding="utf-8", newline="")
        return True
    except (OSError, ValueError, TypeError) as exc:
        messagebox.showerror("Could not save file", str(exc), parent=parent)
        return False


def open_file(parent, patterns="*.json *.txt"):
    path = filedialog.askopenfilename(
        parent=parent, filetypes=[("Supported files", patterns), ("All files", "*")],
    )
    if not path:
        return None
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(24 * 1024 * 1024 + 1)
        if len(data) > 24 * 1024 * 1024:
            raise ValueError("Choose a file up to 24 MiB. Use the CLI for larger recordings.")
        return data.decode("utf-8-sig")
    except (OSError, ValueError) as exc:
        messagebox.showerror("Could not open file", str(exc), parent=parent)
        return None


def _print(win, text):
    if not messagebox.askokcancel("Print report", "Send this report to the default printer?", parent=win):
        return
    try:
        if os.name == "nt":
            # Windows shell printing is asynchronous. Keep a user-selected text file.
            path = filedialog.asksaveasfilename(parent=win, initialfile="OpenMaxFire report.txt",
                                               defaultextension=".txt", filetypes=[("Text", "*.txt")])
            if not path:
                return
            if Path(path).suffix.lower() != ".txt":
                raise ValueError("Use a .txt file for printing.")
            Path(path).write_text(text, encoding="utf-8")
            os.startfile(path, "print")
        else:
            result = subprocess.run([shutil.which("lp") or "lpr"], input=text.encode("utf-8"),
                                    capture_output=True, timeout=10)
            if result.returncode:
                raise OSError(result.stderr.decode(errors="replace") or "Printer unavailable")
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        messagebox.showerror("Printing failed", str(exc), parent=win)


def show_text(parent, title, value, filename=None):
    """A selectable, read-only report with save and local print options."""
    text = _text(value)
    owner = parent.winfo_toplevel()
    win = popup(parent, title) if modal_owner(parent) else tk.Toplevel(parent)
    win.title(title)
    win.transient(owner)
    win.bind("<Escape>", lambda _e: win.destroy())
    container = ttk.Frame(win, padding=12)
    container.pack(expand=True, fill="both")
    container.columnconfigure(0, weight=1)
    container.rowconfigure(0, weight=1)
    box = tk.Text(container, width=90, height=24, wrap="none", font="TkFixedFont",
                  relief="flat", padx=10, pady=8, bg="#f4f7fa", fg="#223746")
    vs = ttk.Scrollbar(container, command=box.yview)
    hs = ttk.Scrollbar(container, command=box.xview, orient="horizontal")
    box.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
    box.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    box.insert("1.0", text)
    box.configure(state="disabled")
    buttons = ttk.Frame(container, padding=(0, 10, 0, 0))
    buttons.grid(row=2, column=0, columnspan=2, sticky="ew")
    name = filename or ("report.txt" if isinstance(value, str) else "report.json")
    ttk.Button(buttons, text="Save as...", command=lambda: save_file(win, name, text),
               style="Accent.TButton").pack(side="left")
    if os.name == "nt" or shutil.which("lp") or shutil.which("lpr"):
        ttk.Button(buttons, text="Print...", command=lambda: _print(win, text)).pack(side="left", padx=8)
    ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
    return win


class Table(ttk.Frame):
    """Single-selection list with horizontal and vertical scrolling."""

    def __init__(self, parent, columns, height=8, **kwargs):
        super().__init__(parent, **kwargs)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        names = tuple(f"c{i}" for i in range(len(columns)))
        self.tree = ttk.Treeview(self, columns=names, show="headings", selectmode="browse", height=height)
        for name, (label, width) in zip(names, columns):
            self.tree.heading(name, text=label, anchor="w")
            self.tree.column(name, width=width, minwidth=min(width, 60), anchor="w")
        vs = ttk.Scrollbar(self, command=self.tree.yview)
        hs = ttk.Scrollbar(self, command=self.tree.xview, orient="horizontal")
        self.tree.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.tree.tag_configure("odd", background="#f3f7f9")

    def rows(self, rows):
        # Update in place so polls don't jump back to the first row.
        children = self.tree.get_children()
        size = 0
        for size, row in enumerate(rows, start=1):
            i = size - 1
            if i < len(children):
                self.tree.item(str(i), values=row)
            else:
                self.tree.insert("", "end", iid=str(i), values=row, tags=("odd",) if i % 2 else ())
        if size < len(children):
            self.tree.delete(*children[size:])

    def index(self):
        selected = self.tree.selection()
        return int(selected[0]) if selected else None


class Trend(tk.Canvas):
    """A uniform sample-axis chart. Missing samples leave gaps in the line."""

    def __init__(self, parent, height=100, **kwargs):
        super().__init__(parent, bg="#f5f8fa", highlightthickness=0, width=150, height=height, **kwargs)
        self.values = []
        self.unit = ""
        self.marker = None
        self.bind("<Configure>", self._draw)

    def plot(self, values, unit=""):
        self.values = [v if isinstance(v, (int, float)) and math.isfinite(v) else None for v in values]
        self.unit = unit
        self._draw()

    def mark(self, index):
        self.marker = index
        self._draw()

    def _draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        values = self.values
        usable = [v for v in values if v is not None]
        if len(usable) < 2:
            self.create_text(w/2, h/2, text="Waiting for readings", font="TkDefaultFont", fill="#526875")
            return
        lo, hi = min(usable), max(usable)
        span = hi - lo or 1
        x0 = min(w/3, 76)
        for y, v in [(14, hi), (h-14, lo)]:
            self.create_text(x0-7, y, anchor="e", text=f"{v:,.4g} {self.unit}".strip(),
                             fill="#466173", font="TkSmallCaptionFont")
            self.create_line(x0, y, w-9, y, fill="#dae4e9")
        line = []
        for i, v in enumerate(values):
            x = x0 + (w-x0-10)*i/(len(values)-1)
            if i == self.marker:
                self.create_line(x, 3, x, h-3, fill="#829ba7", dash=(4, 3))
            if v is not None:
                y = 14+(h-28)*(hi-v)/span if hi != lo else h/2
                line.extend((x, y))
                if i == self.marker:
                    self.create_oval(x-3, y-3, x+3, y+3, fill="#1c4256", outline="")
            if v is None or i == len(values)-1:
                if len(line) >= 4:
                    self.create_line(*line, fill="#cf531b", width=2)
                elif line:
                    self.create_oval(line[0]-1, line[1]-1, line[0]+1, line[1]+1, fill="#cf531b", outline="")
                line = []
