"""Native, browser-free OpenMaxFire controls using the standard Tk toolkit."""
from __future__ import annotations

import tkinter as tk


def launch(app) -> None:
    """Run a desktop session for the caller-owned Workspace on the main thread."""
    from .main import Desktop
    try:
        root = tk.Tk(className="OpenMaxFire")
    except tk.TclError as exc:
        raise RuntimeError("Could not open a desktop window. Run this on a graphical desktop "
                           "with Python's Tk support installed, or use openmaxfire shell.") from exc

    try:
        desktop = Desktop(root, app)
        try:
            root.mainloop()
        finally:
            desktop.shutdown()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
