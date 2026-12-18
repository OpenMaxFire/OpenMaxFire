"""Tk session, source selection and main-thread dispatch."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import gc
import time
import tkinter as tk
from tkinter import font, messagebox, ttk

from ..._version import __version__
from ...compatibility import FIRMWARE_ISSUE_URL, FIRMWARE_NOTICE, MODIFICATION_NOTICE, PROJECT_CONTACT_EMAIL
from .widgets import enabled, popup


def style_window(root):
    theme = ttk.Style(root)
    if "clam" in theme.theme_names():
        theme.theme_use("clam")
    normal = font.nametofont("TkDefaultFont", root)
    size = abs(normal.cget("size"))
    bold = (normal.actual("family"), size, "bold")
    head = (normal.actual("family"), size + 2, "bold")
    fg, line, navy = "#203344", "#d6e0e6", "#182c3a"
    theme.configure(".", font=normal, background="white", foreground=fg,
                    bordercolor=line, darkcolor=line, lightcolor="white",
                    fieldbackground="white", troughcolor="#eef3f6", selectbackground="#175872",
                    selectforeground="white")
    theme.configure("TNotebook", background="#edf2f5", borderwidth=0, tabmargins=(8, 5, 0, 0))
    theme.configure("TNotebook.Tab", background="#edf2f5", borderwidth=0, padding=(10, 7))
    theme.map("TNotebook.Tab", background=[("selected", "white"), ("active", "#e0e9ef")],
              foreground=[("selected", "#b43e0c"), ("disabled", "#86959e")])
    theme.configure("TLabelframe", relief="solid", borderwidth=1)
    theme.configure("TLabelframe.Label", font=bold)
    theme.configure("TButton", background="#f4f7f9", padding=(9, 5), relief="flat", width=-2)
    theme.map("TButton", background=[("disabled", "#f4f6f7"), ("pressed", "#dae5ec"), ("active", "#e8eff4")],
              foreground=[("disabled", "#81929c")])
    for name, bg, hover in [("Accent", "#bf460f", "#9d3508"), ("Start", "#097559", "#075942"),
                             ("Stop", "#b4372d", "#902219"), ("Bar", "#2c4455", "#3c596f")]:
        key = f"{name}.TButton"
        theme.configure(key, font=bold, background=bg, bordercolor=bg, darkcolor=bg, lightcolor=bg,
                        foreground="white", padding=(10, 6))
        colors = [("disabled", "#e9eff2"), ("pressed", hover), ("active", hover)]
        theme.map(key, background=colors, bordercolor=colors, darkcolor=colors, lightcolor=colors,
                  foreground=[("disabled", "#748794"), ("active", "white")])
    theme.configure("Muted.TLabel", foreground="#546b79")
    theme.configure("Heading.TLabel", font=head)
    theme.configure("Bold.TLabel", font=bold)
    theme.configure("Good.TLabel", foreground="#087352")
    theme.configure("Warn.TLabel", foreground="#ac3e12")
    theme.configure("Treeview", rowheight=max(24, normal.metrics("linespace")+7))
    theme.configure("Treeview.Heading", background="#e8eff3", font=bold, padding=(4, 5))
    theme.map("Treeview", background=[("selected", "#245776")], foreground=[("selected", "white")])
    theme.map("TCombobox", fieldbackground=[("readonly", "#fff")], selectforeground=[("readonly", fg)],
              selectbackground=[("readonly", "#fff")])
    theme.configure("TCombobox", padding=4)
    theme.configure("Bar.TFrame", background=navy)
    theme.configure("Bar.TLabel", font=normal, background=navy, foreground="white")
    theme.configure("Title.Bar.TLabel", font=(normal.actual("family"), size+4, "bold"))
    theme.configure("Footer.TLabel", padding=(8, 5), foreground="#475d6b", background="#edf2f5")


# The page registry is loaded only after Tk is requested. Console use has no Tk dependency.
def page_types():
    from .overview import OverviewPage
    from .fuel import SettingsPage, BackupsPage
    from .presets import PresetsPage
    from .monitor import MonitorPage
    from .logs import LogsPage
    from .checkout import CheckoutPage
    return {
        "overview": ("Overview", OverviewPage),
        "settings": ("Fuel settings", SettingsPage),
        "presets": ("Fuel presets", PresetsPage),
        "monitor": ("Monitor", MonitorPage),
        "logs": ("Logs & replay", LogsPage),
        "checkout": ("Checkout", CheckoutPage),
        "backups": ("Backups & reports", BackupsPage),
    }


class Desktop:
    """One workspace, one connection and one serialized, non-Tk I/O worker."""

    def __init__(self, root, workspace):
        self.root = root
        self.workspace = workspace
        self.connection = {}
        self.history = []
        self.profiles = []
        self.log = {"state": "idle", "rows": 0, "fields": [], "format": "csv"}
        self.status = None
        self.failed = self.paused = self.closing = self.switching = False
        self.unit, self.interval = "C", 2
        self.review = self.sound = False
        self.pages = {}
        self.active = None
        self.page_types = page_types()
        # Tk variables and photos have Tcl finalizers. Reclaim old window
        # cycles here on the UI thread before starting the I/O worker.
        gc.collect()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="OpenMaxFire")
        self.pending = deque()
        self._polling = False
        self._timer = self._drain_timer = None
        self._next = float("inf")
        root.title("OpenMaxFire Desktop")
        style_window(root)
        root.configure(background="white")
        w = min(1040, max(840, root.winfo_screenwidth()-46))
        h = min(712, max(580, root.winfo_screenheight()-110))
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 890), min(h, 622))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        header = ttk.Frame(root, style="Bar.TFrame", padding=(15, 9))
        header.pack(fill="x")
        ttk.Label(header, text="OpenMaxFire", style="Title.Bar.TLabel").pack(side="left")
        self.source = ttk.Label(header, text="Connecting...", style="Bar.TLabel")
        self.source.pack(side="left", padx=18)
        self.connect_button = ttk.Button(header, text="Connection...", style="Bar.TButton",
                                         command=self.connection_dialog)
        self.connect_button.pack(side="right")
        self.pause_button = ttk.Button(header, text="Pause", style="Bar.TButton", command=self.toggle_pause)
        self.pause_button.pack(side="right", padx=7)
        ttk.Button(header, text="Help & options", style="Bar.TButton", command=self.help).pack(side="right")
        self.record = ttk.Label(header, text="", style="Bar.TLabel", foreground="#ffc188")
        self.record.pack(side="right", padx=10)
        enabled(self.connect_button, False)
        enabled(self.pause_button, False)
        footer = ttk.Frame(root)
        footer.pack(side="bottom", fill="x")
        self.freshness = ttk.Label(footer, style="Footer.TLabel", text="")
        self.freshness.pack(side="right")
        self.notice = ttk.Label(footer, style="Footer.TLabel", text="Starting...", width=1)
        self.notice.pack(side="left", fill="x", expand=True)
        self.top_alert = tk.Label(root, anchor="w", padx=14, pady=7, wraplength=824,
                                  fg="#84270e", bg="#ffeadc")
        self.book = ttk.Notebook(root)
        self.book.pack(fill="both", expand=True)
        self.book.bind("<<NotebookTabChanged>>", self._tab_change)
        root.bind("<KeyPress>", self._key, add="+")
        self.call("info", self._install, on_error=self._failed_connection)
        self._timer = root.after(150, self._timer_tick)

    @property
    def connected(self):
        return bool(self.connection.get("connected"))

    @property
    def simulated(self):
        return self.connected and self.connection.get("simulated") and not self.connection.get("read_only")

    def note(self, text):
        self.notice.configure(text=str(text).replace("\n", " "))

    def call(self, action, callback, on_error=None, **params):
        """Do all blocking work off Tk. Retain callbacks only on Tk's thread."""
        if self.closing:
            return
        if self.switching and action not in {"connect", "disconnect", "info"}:
            self.note("Wait for the new connection.")
            return
        if action != "info" and self.connection:
            params["expected_session_id"] = self.connection["session_id"]
        future = self.executor.submit(self.workspace.run, action, **params)
        self.pending.append((action, future, callback, on_error))
        if self._drain_timer is None:
            self._drain_timer = self.root.after(20, self._drain)

    def _drain(self):
        self._drain_timer = None
        if self.closing or not self.pending:
            return
        action, future, callback, error = self.pending[0]
        if not future.done():
            self._drain_timer = self.root.after(30, self._drain)
            return
        self.pending.popleft()
        try:
            if self.sound and (future.exception() or action in {"status", "control", "edit"}):
                self.root.bell()
            try:
                data = future.result()
            except Exception as exc:
                if error:
                    error(str(exc))
                else:
                    messagebox.showerror("OpenMaxFire", str(exc), parent=self.root.grab_current() or self.root)
                return
            if data.get("connection"):
                self.connection = data["connection"]
            if "log" in data:
                self.log = data["log"]
            if action == "log" and "state" in data:
                self.log = {k: data[k] for k in ("state", "fields", "format", "rows")}
            if callback:
                callback(data)
        finally:
            if not self.closing:
                self._update_header()
                if self.pending and self._drain_timer is None:
                    self._drain_timer = self.root.after(10, self._drain)

    def _install(self, info):
        self.switching = False
        self.profiles = info.get("profiles", self.profiles)
        self.status = None
        self.failed, self.paused = False, not self.connected
        self.active = None
        self.freshness.configure(text="Reading..." if self.connected else "")
        self.history = [dict(point, time=time.time()+point["elapsed_seconds"])
                        for point in info.get("history", [])]
        self.log = {"state": "idle", "rows": 0, "fields": [], "format": "csv"}
        self.top_alert.pack_forget()
        if self.pages:
            while self.pages:
                self.pages.popitem()[1].destroy()
            gc.collect()
        for key, (title, cls) in self.page_types.items():
            if not self.connected and key not in ("logs", "checkout", "overview"):
                continue
            if not self.connected and key == "overview":
                page = ttk.Frame(self.book)
                ttk.Label(page, text="No controller connected", style="Heading.TLabel").pack(pady=(60, 12))
                ttk.Button(page, text="Choose source...", command=self.connection_dialog).pack()
            else:
                page = cls(self.book, self)
            self.pages[key] = page
            self.book.add(page, text=title)
        # A new notebook can already have its first tab selected before
        # Tk delivers a change event. Activate it before the first reading.
        self.show("overview")
        self.note("Simulator only. Changes stay in this session." if self.simulated else
                  "Serial connection is read-only." if self.connected else "Disconnected.")
        self._update_header()
        if self.connected:
            self.refresh()

    def _update_header(self):
        label = "Simulator" if self.simulated else "Read only  ·  " + str(self.connection.get("port"))
        self.source.configure(text=f"{label}   /   MaxFire {self.connection['profile']}"
                              if self.connected else "Disconnected")
        self.pause_button.configure(text="Resume" if self.paused else "Pause")
        enabled(self.pause_button, self.connected and not self.switching)
        enabled(self.connect_button, not self.switching)
        state = self.log["state"]
        self.record.configure(text=f"REC  {self.log['rows']}" if state == "recording" else
                              "Log paused" if state == "paused" else "")

    def _tab_change(self, _event=None):
        if self.switching:
            return
        name = self.book.select()
        for key, page in self.pages.items():
            if str(page) == name and self.active != key:
                self.active = key
                self._activate()
                break

    def show(self, page):
        if page in self.pages:
            self.book.select(self.pages[page])
            self._tab_change()

    def _activate(self):
        page = self.pages.get(self.active)
        if hasattr(page, "activate"):
            page.activate()
        self._paint()

    def _paint(self):
        page = self.pages.get(self.active)
        if self.status and hasattr(page, "tick"):
            page.tick(self.status)
        if (self.failed or self.paused) and hasattr(page, "stale"):
            page.stale()

    def settings_changed(self):
        for page in self.pages.values():
            if hasattr(page, "invalidate"):
                page.invalidate()
        self._activate()
        self.refresh()

    def _timer_tick(self):
        if not self.closing:
            self._timer = self.root.after(150, self._timer_tick)
            if self.connected and not self.paused and not self.pending and time.monotonic() >= self._next:
                self.refresh()

    def refresh(self):
        if self._polling or self.switching or self.closing or not self.connected:
            return
        self._polling = True
        self.call("status", self._reading, on_error=self._failed_read)

    def _reading(self, result):
        self._polling = False
        self._next = time.monotonic()+self.interval
        self.failed = False
        self.top_alert.pack_forget()
        self.status = result
        s = result["snapshot"]
        self.history.append({**s["telemetry"], "current_heat_level": s["current_heat_level"], "time": time.time()})
        del self.history[:-1800]
        self.freshness.configure(text="Paused" if self.paused else "Updated " + time.strftime("%H:%M:%S"))
        if not s["fresh"]:
            self._alert("Some readings are out of date. Check the connection.")
        self._paint()

    def _alert(self, text):
        self.top_alert.configure(text=text)
        self.top_alert.pack(before=self.book, fill="x")

    def _failed_read(self, message):
        self._polling = False
        self.failed = self.paused = True
        self._alert("Reading failed. Displaying the last values. Resume to retry.  " + message[:200])
        self.freshness.configure(text="Read failed")
        self._paint()

    def toggle_pause(self):
        if self.connected and not self.switching:
            self.paused = not self.paused
            if self.paused:
                self.freshness.configure(text="Paused")
                self._paint()
            else:
                self.refresh()
            self._update_header()

    def _key(self, event):
        if (event.widget.winfo_toplevel() != self.root or self.root.grab_current()
                or event.state & 0x0c):
            return
        key = event.keysym
        if key == "F1":
            self.help()
            return "break"
        if event.widget.winfo_class() in ("TEntry", "Entry", "TCombobox", "Text", "TSpinbox", "Spinbox"):
            return
        if key in ("p", "P"):
            self.toggle_pause()
        elif self.active == "overview" and self.simulated and not self.switching:
            page = self.pages["overview"]
            if key in tuple("12345678"):
                page.levels[int(key)-1].invoke()
            elif key in ("plus", "KP_Add", "minus", "KP_Subtract"):
                (page.up if key in ("plus", "KP_Add") else page.down).invoke()

    def help(self):
        tips = {
            "overview": "Start or stop the simulator and choose heat 1 to 8. If the thermostat is satisfied, "
                        "the current heat may fall below your chosen level. Switches and trim affect the simulator only.",
            "settings": "Choose a fuel and level, change a value and review it before saving. Keep a backup first.",
            "presets": "Choose the model, altitude, fan and fuels. Calculate settings and compare them with "
                       "the stored values. Identity and format rehearsals use disposable copies.",
            "monitor": "Watch live readings, look up a fault, inspect flue history or run diagnostics. "
                       "Availability varies by firmware. A past fault can remain after a condition clears.",
            "logs": "Pick a preset or select readings and start a log. Keep this window running. "
                    "Save before changing sources. Replay a capture separately from the current connection.",
            "checkout": "Work through the 45 checks or inspect one test at a time. "
                        "Sample results cannot confirm hardware performance. Export your report before resetting.",
            "backups": "Use a backup for restoring settings. A report lets you compare just the values it contains.",
        }
        win = popup(self.root, "Help and options")
        body = ttk.Frame(win, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="OpenMaxFire Desktop  " + __version__, style="Heading.TLabel").pack(anchor="w")
        ttk.Label(body, text=tips.get(self.active, tips["overview"]), wraplength=470).pack(anchor="w", pady=12)
        options = ttk.LabelFrame(body, text="Display and controls", padding=12)
        options.pack(fill="x")
        unit = tk.StringVar(win, self.unit)
        rate = tk.StringVar(win, str(self.interval))
        sound = tk.BooleanVar(win, self.sound)
        review = tk.BooleanVar(win, self.review)
        for i, (label, var, values) in enumerate([("Board temperature", unit, ["C", "F"]),
                                                 ("Read every (seconds)", rate, ["1", "2", "5", "10"])]):
            ttk.Label(options, text=label).grid(row=i, column=0, sticky="w", pady=3)
            ttk.Combobox(options, textvariable=var, values=values, state="readonly",
                         width=6).grid(row=i, column=1, padx=12, pady=3)
        for i, (label, var) in enumerate([("Review simulator commands first", review),
                                          ("Sound on readings and commands", sound)], start=2):
            ttk.Checkbutton(options, text=label, variable=var).grid(row=i, column=0, columnspan=2,
                                                                    sticky="w", pady=3)
        ttk.Label(body, text="F1  Help     P  Pause or resume readings     1-8 / + / -  Simulator heat",
                  style="Muted.TLabel").pack(anchor="w", pady=(14, 5))
        ttk.Label(body, text="Bixby MaxFire 110 and 115. Serial access is read-only. Simulator timing and "
                  "sensors are illustrative. Save logs and reports before changing connections or closing.",
                  wraplength=470, style="Muted.TLabel").pack(anchor="w", pady=(0, 12))
        ttk.Label(body, text=MODIFICATION_NOTICE, wraplength=470, style="Warn.TLabel").pack(anchor="w")
        ttk.Label(body, text=FIRMWARE_NOTICE, wraplength=470).pack(anchor="w", pady=10)

        def copy_contact(value):
            win.clipboard_clear()
            win.clipboard_append(value)
            email.configure(text="Support email copied" if value == PROJECT_CONTACT_EMAIL else "Copy support email")
            issue.configure(text="Issue link copied" if value == FIRMWARE_ISSUE_URL else "Copy issue link")

        def accept():
            self.unit, self.interval = unit.get(), int(rate.get())
            self.review, self.sound = review.get(), sound.get()
            win.destroy()
            self._next = time.monotonic()+self.interval
            self._paint()

        email = ttk.Button(body, text="Copy support email", command=lambda: copy_contact(PROJECT_CONTACT_EMAIL))
        email.pack(side="left")
        issue = ttk.Button(body, text="Copy issue link", command=lambda: copy_contact(FIRMWARE_ISSUE_URL))
        issue.pack(side="left", padx=6)
        ttk.Button(body, text="Done", command=accept, style="Accent.TButton").pack(side="right")

    def connection_dialog(self):
        if self.switching or self.closing:
            return
        win = popup(self.root, "Connection")
        body = ttk.Frame(win, padding=18)
        body.pack(expand=True, fill="both")
        ttk.Label(body, text="Select a source", style="Heading.TLabel").pack(anchor="w")
        choice = ttk.Notebook(body)
        choice.pack(fill="both", expand=True, pady=10)
        demo = ttk.Frame(choice, padding=12)
        live = ttk.Frame(choice, padding=12)
        choice.add(demo, text="Simulator")
        choice.add(live, text="Serial (read only)")
        versions = [p["firmware_version"] for p in self.profiles]
        profile = tk.StringVar(win, self.connection.get("profile", "2.06"))
        ttk.Label(demo, text="MaxFire firmware").pack(anchor="w")
        ttk.Combobox(demo, textvariable=profile, values=versions, state="readonly").pack(anchor="w", pady=6)
        ttk.Label(demo, text="Starts a fresh simulated stove. No hardware connection.",
                  wraplength=410).pack(anchor="w", pady=6)
        ttk.Label(live, text="Opening a port may reset a controller. Use a verified isolated "
                             "J3 connection with no reset lead.", style="Warn.TLabel", wraplength=404).pack(anchor="w")
        row = ttk.Frame(live)
        row.pack(fill="x", pady=10)
        devices = ttk.Combobox(row, state="readonly", width=22)
        devices.pack(side="left")
        speed = ttk.Combobox(row, state="readonly", values=["Auto baud", "9600", "19200"], width=10)
        speed.current(0)
        speed.pack(side="left", padx=6)
        ack = tk.BooleanVar(win, False)
        ttk.Checkbutton(live, text="I checked the connection and accept read-only access.",
                        variable=ack).pack(anchor="w")
        info = ttk.Label(live, style="Muted.TLabel", wraplength=400)
        info.pack(anchor="w", pady=(5, 0))

        def scan():
            def loaded(data):
                if not win.winfo_exists():
                    return
                ports = [p["device"] for p in data["ports"]]
                devices.configure(values=ports)
                devices.set(ports[0] if ports else "")
                info.configure(text="" if ports else "No serial ports found. Connect the adapter and scan again.")
            self.call("ports", loaded)
        ttk.Button(row, text="Scan", command=scan).pack(side="left")
        choice.bind("<<NotebookTabChanged>>", lambda e: scan() if choice.index("current") == 1 else None)
        ttk.Label(body, text="Changing sources ends this session. Save your logs and reports first.",
                  wraplength=440, style="Muted.TLabel").pack(anchor="w", pady=(2, 12))
        actions = ttk.Frame(body)
        actions.pack(fill="x")

        def apply(disconnect=False):
            if disconnect:
                params = {}
            elif choice.index("current") == 0:
                params = {"profile": profile.get()}
            elif not devices.get() or not ack.get():
                info.configure(text="Select an available port and confirm read-only access.")
                return
            else:
                params = {"port": devices.get(), "baudrate": int(speed.get()) if speed.current() else None,
                          "ack_live": True}
            if any(job[0] not in ("status", "ports") for job in self.pending):
                messagebox.showinfo("Connection", "Wait for the current task to finish.", parent=win)
                return
            if self._confirm_end(win):
                win.destroy()
                self.switch("disconnect" if disconnect else "connect", **params)

        if self.connected:
            ttk.Button(actions, text="Disconnect", command=lambda: apply(True)).pack(side="left")
        ttk.Button(actions, text="Connect", command=apply, style="Accent.TButton").pack(side="right")
        ttk.Button(actions, text="Cancel", command=win.destroy).pack(side="right", padx=6)

    def switch(self, action, **params):
        self.switching = True
        self.note("Changing connection...")
        self._update_header()
        self.call(action, self._install, on_error=self._failed_connection, **params)

    def _failed_connection(self, message):
        def recover(info):
            if info["connection"]["session_id"] != self.connection.get("session_id"):
                self._install(info)
            self.switching = False
            self._alert("Connection failed. " + message[:200])
        self.call("info", recover)

    def _confirm_end(self, parent):
        logs = self.pages.get("logs")
        if self.log["state"] in ("recording", "paused") or self.log["rows"] > getattr(logs, "saved_rows", 0):
            return messagebox.askokcancel("End session?", "This ends the current log. Only exported files "
                                          "will be kept.", parent=parent, default="cancel")
        return True

    def quit(self):
        if self._confirm_end(self.root):
            self.shutdown()
            self.root.destroy()

    def shutdown(self):
        if not self.closing:
            self.closing = True
            for timer in (self._timer, self._drain_timer):
                if timer is not None:
                    self.root.after_cancel(timer)
            self.executor.shutdown(wait=True, cancel_futures=True)
            self.pending.clear()
