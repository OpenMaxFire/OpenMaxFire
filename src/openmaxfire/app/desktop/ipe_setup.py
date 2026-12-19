"""First-run IPE setup, independent of the controller and application workspace."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser

from ...programmer import ProgrammerError, find_ipecmd, pickit_dependency, save_ipecmd
from .main import style_window
from .widgets import show_text


def prompt_ipe() -> Path | None:
    """Resolve the launcher before startup. Closing the window cancels startup."""
    info = pickit_dependency()
    root = tk.Tk(className="OpenMaxFire")
    result = None

    def check(folder=None):
        nonlocal result
        try:
            result = find_ipecmd() if folder is None else save_ipecmd(folder)
        except ProgrammerError as exc:
            status.configure(text=str(exc))
            return
        root.quit()

    def choose():
        directory = filedialog.askdirectory(parent=root, mustexist=True, title="Choose the MPLAB X IPE folder")
        if directory:
            check(Path(directory))

    def open_vendor(url):
        try:
            if webbrowser.open_new_tab(url):
                return
        except (OSError, webbrowser.Error):
            pass
        show_text(root, "Microchip download", "Copy this link into your browser.\n\n" + url,
                  "Microchip-download.txt")

    try:
        root.title("OpenMaxFire setup")
        style_window(root)
        root.protocol("WM_DELETE_WINDOW", root.quit)
        root.bind("<Escape>", lambda _event: root.quit())
        body = ttk.Frame(root, padding=20)
        body.pack(fill="both", expand=True)
        version = info["version"]
        ttk.Label(body, text=f"OpenMaxFire requires MPLAB X IPE {version}",
                  style="Heading.TLabel").pack(anchor="w")
        ttk.Label(body, wraplength=460, text=(
            f"Choose the v{version} installation folder or its mplab_ipe folder. "
            "OpenMaxFire checks the launcher, saves the location for your account and continues."
        )).pack(anchor="w", pady=(8, 0))
        status = ttk.Label(body, wraplength=460, style="Warn.TLabel",
                           text="The IPECMD launcher was not found." if info["missing"] else info["message"])
        status.pack(anchor="w", pady=6)
        actions = ttk.Frame(body)
        actions.pack(fill="x")
        picker = ttk.Button(actions, text="Choose folder…", command=choose, style="Accent.TButton")
        picker.pack(side="left")
        picker.focus_set()
        ttk.Button(actions, text="Check again", command=check).pack(side="left", padx=8)
        ttk.Button(actions, text="Exit", command=root.quit).pack(side="right")
        ttk.Separator(body).pack(fill="x", pady=16)
        ttk.Label(body, text="Need to install IPE?", style="Bold.TLabel").pack(anchor="w")
        ttk.Label(body, text=info["instructions"], style="Muted.TLabel",
                  wraplength=460).pack(anchor="w", pady=8)
        if info["download_url"]:
            ttk.Button(body, text=f"Download MPLAB X {version}",
                       command=lambda: open_vendor(info["download_url"])).pack(side="left", padx=(0, 8))
        ttk.Button(body, text="Microchip archives", command=lambda: open_vendor(info["archive_url"])).pack(side="left")
        root.mainloop()
    finally:
        root.destroy()
    return result
