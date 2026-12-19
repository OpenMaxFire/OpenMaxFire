"""Native, browser-free OpenMaxFire controls using the standard Tk toolkit."""
from __future__ import annotations

import tkinter as tk


def _launch(app, window) -> None:
    try:
        root = tk.Tk(className="OpenMaxFire")
    except tk.TclError as exc:
        raise RuntimeError("Could not open a desktop window. Run this on a graphical desktop "
                           "with Python's Tk support installed, or use openmaxfire shell.") from exc

    try:
        desktop = window(root, app)
        try:
            root.mainloop()
        finally:
            desktop.shutdown()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def launch(app) -> None:
    """Run a desktop session for the caller-owned Workspace on the main thread."""
    from .main import Desktop
    _launch(app, Desktop)


def launch_image_builder(app) -> None:
    """Open a file-only session without starting monitoring or discovery."""
    from .image_builder import ImageBuilderWindow
    _launch(app, ImageBuilderWindow)
