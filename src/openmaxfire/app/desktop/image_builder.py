"""File-only PIC image editor. All device knowledge belongs to the shared API."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from .settings_report import settings_sections
from .widgets import enabled


_OPERATIONS = {"bootloader": "Bootloader only", "firmware": "Firmware only",
               "both": "Firmware + bootloader", "restore": "Restore backup"}
_LOADERS = {"omf11": "OMF-BL v1.1", "omf1": "OMF-BL v1.0", "stock": "Bixby stock"}
_KINDS = {"full": "Full image", "program": "Program only", "partial": "Partial file", "unknown": "Unknown file"}
_REGIONS = {"reset": "Reset vector", "application": "Application", "integrity": "Integrity record",
            "startup": "Relocated startup", "resident": "Resident loader", "user_ids": "User IDs",
            "configuration": "Configuration", "eeprom": "EEPROM"}


def _read(path, *separate):
    if not path.is_file():
        raise ValueError("Select a regular Intel HEX file.")
    if any(other and path.samefile(other) for other in separate):
        raise ValueError("Select a separate file. A link to the same file cannot verify a readback.")
    with path.open("rb") as stream:
        raw = stream.read(512 * 1024 + 1)
    if not 0 < len(raw) <= 512 * 1024:
        raise ValueError("Choose a nonempty Intel HEX file of at most 512 KiB.")
    return raw


def _identity(summary):
    loader = summary.get("variant") or _LOADERS.get(summary["loader"], "Unknown loader")
    layout = summary["format"]
    settings = f"format {layout:02X}" if layout is not None else "no complete EEPROM"
    version = "MaxFire " + summary["version"] if summary["version"] else "Unknown firmware"
    return f"{version}    ·    {loader}    ·    {settings}"


def _details(image):
    lines = [f"{_KINDS[image['kind']]}    ·    {image['program_words']:,} / 8,192 program words",
             _identity(image)]
    if image["fixture"]:
        lines.append("Offline fixture only. Never program this file.")
    if image.get("provenance"):
        lines.append("Origin    " + image["provenance"])
    if image.get("reset"):
        lines += ["Loader check    " + ("Passed" if image["loader_valid"] else "Failed"),
                  "Patch    " + ("Detected" if image["patch"] else "None detected"),
                  "Reset vector    " + "  ".join(image["reset"]),
                  "Relocated startup    " + "  ".join(image["startup"]),
                  "Integrity record    " + "  ".join(image["integrity"])]
    if image.get("user_ids"):
        lines += ["User IDs    " + "  ".join(image["user_ids"]),
                  "Configuration    " + image["configuration"],
                  "Device ID    " + (image["device_id"] or "Absent from export")]
    if image.get("checksum"):
        state = "valid" if image["checksum_valid"] else "invalid"
        lines.append(f"EEPROM checksum    {image['checksum']}  ({state})")
    lines += ["SHA-256", image["sha256"]]
    return "\n".join(lines)


class ImageBuilderWindow:
    """A standalone root or a modal window within the normal desktop."""

    def __init__(self, window, workspace):
        self.window, self.workspace = window, workspace
        self.source = self.restore = self.exported = self.readback = None
        self.inspection = self.preview = self.result = None
        self.busy = False
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ImageBuilder")
        if isinstance(window, tk.Tk):
            from .main import style_window
            style_window(window)
        window.title("Image builder  ·  OpenMaxFire")
        window.minsize(760, 530)
        window.geometry(f"{min(970, window.winfo_screenwidth()-36)}x{min(664, window.winfo_screenheight()-84)}")
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda e: self.close() if isinstance(e.widget, tk.Misc) else None)
        window.bind("<Destroy>", self._destroyed, add="+")
        self.fixture = tk.BooleanVar(window)
        self.migrate = tk.BooleanVar(window, True)
        header = ttk.Frame(window, style="Bar.TFrame", padding=(18, 11))
        header.pack(fill="x")
        ttk.Label(header, text="Image builder", style="Title.Bar.TLabel").pack(side="left")
        ttk.Label(header, text="PIC16F877A    /    Offline files only", style="Bar.TLabel").pack(side="right")
        self.status = ttk.Label(window, style="Footer.TLabel", width=1)
        self.status.pack(side="bottom", fill="x")
        body = ttk.Frame(window, padding=(16, 12))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="y")
        ttk.Separator(body, orient="vertical").pack(side="left", fill="y", padx=16)
        self._controls(left)
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.title = ttk.Label(right, style="Heading.TLabel")
        self.title.pack(anchor="w", pady=(0, 8))
        buttons = ttk.Frame(right)
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        self.copy = ttk.Button(buttons, text="Copy path", command=self.copy_path)
        self.copy.pack(side="left")
        self.export = ttk.Button(buttons, text="Export full HEX", command=self.export_image, style="Start.TButton")
        self.export.pack(side="right")
        self.text = tk.Text(right, width=1, height=1, padx=12, pady=8, wrap="word", spacing1=3,
                            font="TkDefaultFont", foreground="#203344", background="#f4f7f9", relief="flat")
        scrollbar = ttk.Scrollbar(right, command=self.text.yview)
        scrollbar.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.pack(fill="both", expand=True)
        self.text.tag_configure("heading", font="TkHeadingFont", spacing1=12, spacing3=3)
        self.text.tag_configure("warning", foreground="#9d3508")
        self._render()

    def _controls(self, left):
        ttk.Label(left, text="1    Open a backup", style="Bold.TLabel").pack(anchor="w")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(7, 5))
        self.open = ttk.Button(row, text="Open HEX…", command=self.open_source)
        self.open.pack(side="left")
        self.preserve = ttk.Button(row, text="Preserve copy", command=lambda: self._submit("preserve"))
        self.preserve.pack(side="left", padx=(6, 0))
        self.filename = ttk.Label(left, text="No file selected", width=30, style="Muted.TLabel")
        self.filename.pack(anchor="w")
        self.fixture_box = ttk.Checkbutton(left, text="Offline fixture mode", variable=self.fixture,
                                            command=self._mode_changed)
        self.fixture_box.pack(anchor="w", pady=(5, 12))
        ttk.Label(left, text="2    Choose changes", style="Bold.TLabel").pack(anchor="w")
        self.operation = ttk.Combobox(left, width=24, state="readonly", values=list(_OPERATIONS.values()))
        self.operation.current(0)
        self.operation.pack(fill="x", pady=(6, 3))
        self.targets = ttk.Frame(left)
        self.targets.pack(fill="x")
        self.targets.columnconfigure(1, weight=1)
        self.version = ttk.Combobox(self.targets, state="readonly", width=13, values=("2.02", "2.06", "2.70", "2.71"))
        self.loader = ttk.Combobox(self.targets, state="readonly", width=13, values=list(_LOADERS.values()))
        for i, (name, box) in enumerate((("Firmware", self.version), ("Bootloader", self.loader))):
            ttk.Label(self.targets, text=name).grid(row=i, column=0, sticky="w", padx=(0, 6))
            box.grid(row=i, column=1, sticky="ew", pady=3)
            box.current(0)
        for box in (self.operation, self.version, self.loader):
            box.bind("<<ComboboxSelected>>", self._edited)
        self.migrate_box = ttk.Checkbutton(self.targets, text="Migrate settings if needed", variable=self.migrate,
                                            command=self._edited)
        self.migrate_box.grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        self.restore_button = ttk.Button(left, command=self.open_restore, width=24)
        self.review = ttk.Button(left, text="Preview changes", command=lambda: self._submit("preview"),
                                 style="Accent.TButton")
        self.review.pack(fill="x", pady=(7, 13))
        ttk.Label(left, text="3    Check a readback", style="Bold.TLabel").pack(anchor="w")
        self.compare = ttk.Button(left, command=self.compare_file)
        self.compare.pack(fill="x", pady=(6, 0))

    def _enable(self):
        op = self.operation_id
        can_build = bool(self.inspection and not self.inspection["blockers"])
        for widget, allowed in (
            (self.open, True), (self.fixture_box, True), (self.preserve, self.source),
            (self.operation, can_build), (self.version, can_build and op in ("firmware", "both")),
            (self.migrate_box, can_build and op in ("firmware", "both")),
            (self.loader, can_build and op in ("bootloader", "both")), (self.restore_button, can_build),
            (self.review, can_build and (op != "restore" or self.restore)), (self.compare, can_build),
            (self.copy, self.result and self.result.get("path")), (self.export, self.preview and not self.exported),
        ):
            enabled(widget, allowed and not self.busy)
        self.export.configure(text="Export test file" if self.fixture.get() else "Export full HEX")
        self.compare.configure(text="Compare with export…" if self.exported else "Compare with source…")
        if op == "restore":
            self.targets.pack_forget()
            self.restore_button.configure(text=self.restore.name if self.restore else "Earlier backup…")
            self.restore_button.pack(fill="x", before=self.review, pady=6)
        else:
            self.restore_button.pack_forget()
            self.targets.pack(fill="x", before=self.review)

    @property
    def operation_id(self):
        return tuple(_OPERATIONS)[self.operation.current()]

    def _choose(self, title):
        name = filedialog.askopenfilename(parent=self.window, title=title,
                                          filetypes=[("Intel HEX and fixtures", "*.hex *.HEX *.offline *.original"),
                                                     ("All files", "*")])
        return Path(name) if name else None

    def open_source(self):
        path = self._choose("Open a backup or inspect a HEX file")
        if path:
            self.source, self.restore = path, None
            self.filename.configure(text=path.name)
            self.migrate.set(True)
            self._mode_changed()

    def open_restore(self):
        path = self._choose("Select an earlier full backup of this controller")
        if path:
            self.restore = path
            self._edited()

    def _mode_changed(self):
        self.inspection = None
        self._edited()
        if self.source:
            self._submit("inspect")

    def _edited(self, _event=None):
        self.preview = self.exported = self.result = None
        self._render()

    def compare_file(self):
        path = self._choose("Open an independently captured full readback")
        if path:
            self.readback = path
            self._submit("compare", readback=path)

    def export_image(self):
        if self.preview:
            self._submit("export", preview_id=self.preview["preview_id"])

    def _submit(self, action, **params):
        if self.busy or not self.source:
            return
        self.busy = True
        self.status.configure(text="Checking local files…")
        self._enable()
        if action in ("preview", "export"):
            op = self.operation_id
            params["operation"] = op
            if op in ("firmware", "both"):
                params.update(version=self.version.get(), migrate=self.migrate.get())
            if op in ("bootloader", "both"):
                params["loader"] = tuple(_LOADERS)[self.loader.current()]
            if op == "restore":
                params["restore"] = self.restore
        expected = self.exported if action == "compare" and self.exported else self.source
        known = self.preview["target"] if expected != self.source else self.inspection
        if action == "preview" or (action in ("preserve", "compare") and not self.exported):
            self.preview = self.exported = None
        future = self.worker.submit(_run, self.workspace, action, expected, known, self.fixture.get(), params)

        def done():
            if not future.done():
                self.window.after(25, done)
                return
            self.busy = False
            try:
                self.result = future.result()
            except (ValueError, OSError, RuntimeError) as exc:
                self.result = None
                if action != "compare":
                    self.preview = self.exported = None
                self._enable()
                self._display("Could not finish", [("Check the selected files", str(exc), "warning")])
                self.status.configure(text="The comparison is incomplete." if action == "compare" else
                                      "Review the error and open the input again.")
                return
            if action == "inspect":
                self.inspection = self.result["source"]
                self.version.set(self.inspection["version"] or "2.02")
            if action in ("preview", "export"):
                self.preview = self.result
                self.exported = Path(self.result["path"]) if action == "export" else None
            self._render()

        self.window.after(15, done)

    def _render(self):
        self._enable()
        image, result = self.inspection, self.result or {}
        if not image:
            self.status.configure(text="All actions use local files. No hardware access.")
            self._display("Start with a HEX file", [
                ("Inspect or preserve", "Open a full PIC16F877A backup. You can also inspect and preserve unknown "
                 "or incomplete files. Keep your backups private.", ""),
                ("Preview and export", "Choose firmware, a bootloader, both or an earlier backup. Review every "
                 "changed region before exporting a new full image. Your source file stays untouched.", ""),
                ("Verify independently", "Compare a separate full readback with the opened file or your export.", ""),
                ("Testing", "Use offline fixture mode for simulated and archived images. Never program test files.", "warning"),
            ])
            return
        parts = []
        title = "Inspect backup"
        if result.get("path"):
            title = "Export saved" if "target" in result else "Original preserved"
            parts.append(("Saved file", result["path"], ""))
        if "matches" in result:
            title = "Contents match" if result["matches"] else "Readback mismatch"
            parts.append(("Files compared", f"Expected    {self.exported or self.source}\nReadback    {self.readback}", ""))
            parts.append(("Coverage", "8,192 program words, 256 EEPROM bytes, user IDs and configuration.", ""))
        elif "target" in result:
            if "path" not in result:
                title = "Preview changes"
            parts.append(("Source → target", _identity(image) + "\n→  " + _identity(result["target"]), ""))
            if result["operation"] == "restore":
                parts.append(("Earlier backup", str(self.restore), ""))
            if result.get("logical_crc32"):
                parts.append(("Logical application CRC-32", result["logical_crc32"], ""))
        if image["blockers"]:
            title = "Original preserved" if result.get("path") else "Inspection only"
            parts.append(("Export blocked", "\n".join(image["blockers"]), "warning"))
        if result.get("warnings"):
            parts.append(("Review", "\n".join(result["warnings"]), "warning"))
        if result.get("changes"):
            rows, ranges = [], []
            for name, region in result["changes"].items():
                label = _REGIONS.get(name, name)
                unit = "bytes" if name == "eeprom" else "words"
                rows.append(f"{label}    {region['changed']:,} / {region['total']:,} {unit}")
                if region["ranges"]:
                    ranges.append(label + "    " + ", ".join(region["ranges"]))
            parts.append(("Changed locations", "\n".join(rows), ""))
            parts.append(("Writable addresses in hexadecimal", "\n".join(ranges) or "No writable changes", ""))
            for heading, lines in settings_sections(result.get("migration") or {}):
                parts.append((heading, "\n".join(lines), ""))
        for name in ("target", "readback"):
            if name in result:
                parts.append((name.title(), _details(result[name]), ""))
        if "matches" in result:
            parts.append(("Expected", _details(result["source"]), ""))
        else:
            parts.append(("Source", str(self.source) + "\n" + _details(image), ""))
        self.status.configure(text="Private files and reports are under " + str(self.workspace.directory / "images"))
        self._display(title, parts)

    def _display(self, title, parts):
        self.title.configure(text=title)
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for name, body, tag in parts:
            self.text.insert("end", name + "\n", "heading")
            self.text.insert("end", body + "\n", tag)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def copy_path(self):
        self.window.clipboard_clear()
        self.window.clipboard_append(self.result["path"])
        self.status.configure(text="Copied the saved file path.")

    def close(self):
        if self.busy:
            self.status.configure(text="Wait for the file operation to finish before closing.")
            return
        self.window.destroy()

    def _destroyed(self, event):
        if event.widget is self.window:
            self.shutdown()

    def shutdown(self):
        self.worker.shutdown(wait=True, cancel_futures=True)


def _run(workspace, action, path, known, fixture, params):
    """Read exact bytes in the worker. Never parse or program an image in Tk."""
    source = _read(path)
    if known and sha256(source).hexdigest() != known["sha256"]:
        raise ValueError("The opened file changed on disk. Open it again before continuing.")
    for field in ("restore", "readback"):
        if field in params:
            params[field] = _read(params[field], path)
    return workspace.run("image-" + action, source=source, fixture=fixture, **params)
