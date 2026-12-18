"""Native QuickCal comparisons and a separate, read-only setup rehearsal."""

from datetime import date
import tkinter as tk
from tkinter import ttk

from .fuel import field_label, field_value, review_change
from .widgets import Table, enabled, popup, save_file, show_text


_INPUTS = (
    ("model", "Stove"), ("altitude", "Altitude"), ("fan_curve", "Fan"),
    ("feed_wheel", "Feed wheel"), ("fuel_a", "Fuel A"), ("fuel_b", "Fuel B"),
)


def _levels(data):
    return [
        (level, *(data[bank]["values"][f"{bank}.{setting}.level_{level}"]
                  for bank in ("fuel_a", "fuel_b")
                  for setting in ("fan", "feed", "ash_increment")))
        for level in range(1, 9)
    ]


def _bytes(changes):
    return [f"{c['address']}   {c['before']} → {c['after']}   {', '.join(c['fields'])}" for c in changes]


def _details(data):
    a, b = data["fuel_a"], data["fuel_b"]
    labels = a["labels"]
    lines = [
        f"BixCheck {a['bixcheck_version']}    Firmware {data['firmware_version']}",
        f"{labels['model']}    {labels['altitude']}",
        f"{labels['fan_curve']}    {labels['feed_wheel']}",
        f"Fuel A   {labels['fuel']}    Fuel B   {b['labels']['fuel']}",
        *a["warnings"], "", f"{'Calculated settings':<42} {'Fuel A':>9} {'Fuel B':>9}",
    ]
    for key, value in a["values"].items():
        other = b["values"][key.replace("fuel_a.", "fuel_b.")]
        lines.append(f"{field_label(key):<42} {field_value(value):>9} {field_value(other):>9}")
    lines.extend(["", "Each comparison starts from the same saved settings."])
    for form in (a, b):
        lines.extend(["", f"Fuel {form['bank']} only    Checksum {form['checksum']}"])
        lines.extend(_bytes(form["changes"]) or ["Already matches."])
    return "\n".join(lines)


def _impact(data):
    impact = data["quickcal"]["format_impact"]
    extra = impact["unrepresented_nonzero_bits"]
    controls = impact["fuel_controls"]
    description = (
        "This version of BixCheck clears memory before setup. Values outside its controls could be lost."
        if impact["full_zero_pass"] else
        "A full erase was not confirmed for this version. The rehearsal keeps bytes outside the known controls."
    )
    return (f"{description}\n\nFuel A has {controls['A']} settings and Fuel B has {controls['B']}. "
            f"Addresses with other nonzero data: {len(extra)}.")


def _setup_report(data):
    quick = data["quickcal"]
    identity = quick["individualization"]
    lines = ["Preview only. Saved settings are unchanged.", "",
             f"Model    {identity['model_name']}", f"Serial   {identity['serial_number']}",
             f"Date     {identity['production_date']} (MMDDYYYY)", *identity["warnings"]]
    if scratch := data.get("rehearsal"):
        validation = scratch["validation"]
        lines.extend(["", "Temporary copy with both fuels and the proposed identity",
                      f"{scratch['changed_bytes']} bytes changed    Checksum {scratch['checksum']}",
                      "Validation passed." if validation["valid"] else "Validation failed."])
        lines.extend(issue["message"] for issue in validation["issues"])
        for change in scratch["field_changes"]:
            label = field_label(change["name"], with_bank=True)
            before, after = (field_value(change[k], change["unit"]) for k in ("before", "after"))
            lines.append(f"{label:<45} {before} → {after}")
    lines.extend(["", "Identity changes only", *(_bytes(identity["changes"]) or ["Already matches."]),
                  "", "Format preview", _impact(data)])
    for address, bits in quick["format_impact"]["unrepresented_nonzero_bits"].items():
        lines.append(f"{address}    {bits}")
    return "\n".join(lines)


class PresetsPage(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        self._available = app.connected and app.connection["format"] != "04"
        if not self._available:
            text = ("Firmware 2.02 has no matching BixCheck fuel calculator. "
                    "Open Fuel settings to see its saved values." if app.connected else
                    "Connect a stove or choose a simulator to calculate fuel presets.")
            ttk.Label(self, text=text, wraplength=560).pack(pady=24)
            if app.connected:
                ttk.Button(self, text="Fuel settings", command=lambda: app.show("settings")).pack()
            return

        self._generation = 0
        self._busy = False
        self._data = None
        self.inputs = {}
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        header = ttk.Frame(self)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(header, text="Fuel presets", style="Heading.TLabel").pack(side="left")
        self.version = ttk.Label(header, style="Muted.TLabel")
        self.version.pack(side="left", padx=12)
        self.setup = ttk.Button(header, text="Setup preview...", command=self._setup_dialog)
        self.setup.pack(side="right")
        self.save = ttk.Button(header, text="Save preview...", command=self._save)
        self.save.pack(side="right", padx=6)

        group = ttk.LabelFrame(self, text="Calculator", padding=10)
        group.grid(row=1, column=0, sticky="ns", padx=(0, 12))
        for i, (key, title) in enumerate(_INPUTS):
            ttk.Label(group, text=title).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=6)
            combo = ttk.Combobox(group, width=21, state="readonly")
            combo.grid(row=i, column=1, sticky="ew", pady=4)
            combo.bind("<<ComboboxSelected>>", self._selected)
            self.inputs[key] = combo
        self.calculate = ttk.Button(group, text="Calculate", command=self._calculate, style="Accent.TButton")
        self.calculate.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        compare = ttk.Frame(self)
        compare.grid(row=1, column=1, sticky="nsew")
        compare.columnconfigure(0, weight=1)
        compare.rowconfigure(1, weight=1)
        ttk.Label(compare, text="Calculated values by heat level").grid(row=0, sticky="w", pady=(0, 6))
        columns = [("Level", 54)] + [(f"{bank} {name}", width) for bank in "AB"
                                     for name, width in (("fan %", 68), ("feed %", 73), ("ash", 58))]
        self.table = Table(compare, columns, height=8)
        self.table.grid(row=1, sticky="nsew")
        bar = ttk.Frame(compare)
        bar.grid(row=2, sticky="ew", pady=(6, 0))
        self.details = ttk.Button(bar, text="All settings...", command=self._details)
        self.details.pack(side="right")
        ttk.Label(bar, text="Ash is the amount added per feed.", style="Muted.TLabel").pack(side="left")

        self.message = ttk.Label(self, wraplength=790)
        self.message.grid(row=2, column=0, columnspan=2, sticky="w", pady=8)
        footer = ttk.Frame(self)
        footer.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Label(footer, text="Review changes before saving." if app.simulated else
                  "Read only. Compare with saved settings.", style="Muted.TLabel").pack(side="left")
        self.reviews = {}
        for bank in ("both", "B", "A"):
            title = "Review both fuels..." if bank == "both" else f"Review Fuel {bank}..."
            btn = ttk.Button(footer, text=title, command=lambda key=bank: self._review(key))
            btn.pack(side="right", padx=(6, 0))
            self.reviews[bank] = btn
        self.invalidate()

    def activate(self):
        if self._available and not self._data and not self._busy:
            self._calculate()

    def invalidate(self):
        if self._available:
            self._generation += 1
            self._data = None
            self.table.rows([])
            self.message.configure(text="Calculate to see both fuels.")
            self._enable(False)

    def _enable(self, busy):
        self._busy = busy
        ready = bool(self._data) and not busy
        for combo in self.inputs.values():
            enabled(combo, not busy and bool(combo["values"]))
        enabled(self.calculate, not busy)
        for btn in (self.save, self.setup, self.details):
            enabled(btn, ready)
        for btn in self.reviews.values():
            enabled(btn, ready and self.inputs["feed_wheel"].current() == 0)

    def _selected(self, event):
        if event.widget is self.inputs["model"]:
            self.inputs["fan_curve"].current(event.widget.current())
        self.invalidate()

    def _request(self, params, callback):
        generation = self._generation
        self._enable(True)

        def finish(data=None, error=None):
            if not self.winfo_exists() or generation != self._generation:
                return
            self._enable(False)
            if error is not None:
                self.message.configure(text=error, style="Warn.TLabel")
            else:
                callback(data)

        self.app.call("calibration", finish, on_error=lambda msg: finish(error=msg), **params)

    def _calculate(self):
        self.invalidate()
        self.message.configure(text="Reading settings and calculating both fuels...", style="Muted.TLabel")
        params = {key: box.current() for key, box in self.inputs.items() if box.get() and box.current() >= 0}
        self._request(params, self._result)

    def _result(self, data):
        self._data = data
        form = data["fuel_a"]
        self.version.configure(text=f"BixCheck {form['bixcheck_version']}")
        values = dict(data["quickcal"]["settings"], feed_wheel=form["selection"]["feed_wheel"])
        for key, box in self.inputs.items():
            box.configure(values=data["choices"]["fuel" if key.startswith("fuel_") else key])
            box.current(values[key])
        self.table.rows(_levels(data))
        if values["feed_wheel"]:
            self.message.configure(text="Beveled wheel is experimental. Choose the regular wheel to review changes.",
                                   style="Warn.TLabel")
        else:
            self.message.configure(text="These choices calculate a preset. They do not switch the active fuel.",
                                   style="Muted.TLabel")
        self._enable(False)

    def _review(self, bank):
        if not self._data or self._busy or self._data["fuel_a"]["selection"]["feed_wheel"]:
            return
        params = dict(self._data["quickcal"]["settings"], bank=bank,
                      source_sha256=self._data["fuel_a"]["source_sha256"])
        self._request(params, lambda data: review_change(self, self.app, data, "calibration", params))

    def _details(self):
        show_text(self, "All calculated settings", _details(self._data), "fuel-presets.txt")

    def _save(self):
        save_file(self, "fuel-presets.json", self._data)

    def _setup_dialog(self):
        data = self._data
        dialog = popup(self, "Setup preview")
        area = ttk.Frame(dialog, padding=16)
        area.pack(fill="both", expand=True)
        ttk.Label(area, text="Preview only. No settings will be saved.", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(area, text=_impact(data), wraplength=455).pack(anchor="w", pady=10)
        if data["fuel_a"]["selection"]["feed_wheel"]:
            ttk.Label(area, text="Choose the regular wheel to preview the stove identity.",
                      style="Warn.TLabel").pack(anchor="w")
            ttk.Button(area, text="Close", command=dialog.destroy).pack(anchor="e", pady=8)
            return
        model = data["fuel_a"]["labels"]["model"]
        ttk.Separator(area).pack(fill="x", pady=8)
        title = "Rehearse setup on a temporary copy" if self.app.simulated else "Preview stove identity"
        ttk.Label(area, text=f"{title}   ·   {model}").pack(anchor="w")
        fields = ttk.Frame(area)
        fields.pack(anchor="w", pady=10)
        stamp = tk.StringVar(master=dialog)
        serial = tk.StringVar(master=dialog)
        ttk.Label(fields, text="Production date").grid(row=0, column=0, sticky="w")
        ttk.Entry(fields, width=13, textvariable=stamp).grid(row=0, column=1, padx=8)
        ttk.Label(fields, text="MMDDYYYY").grid(row=0, column=2, sticky="w")
        ttk.Button(fields, text="Today", command=lambda: stamp.set(date.today().strftime("%m%d%Y"))).grid(
            row=0, column=3, padx=6)
        ttk.Label(fields, text="Serial number").grid(row=1, column=0, sticky="w")
        ttk.Entry(fields, width=13, textvariable=serial).grid(row=1, column=1, padx=8, pady=8)
        ttk.Label(fields, text="Blank keeps the current serial.").grid(row=1, column=2, columnspan=2, sticky="w")
        warning = ttk.Label(area, style="Warn.TLabel")
        warning.pack(anchor="w")

        def submit():
            value = stamp.get().strip()
            try:
                if len(value) != 8 or not value.isascii() or not value.isdigit():
                    raise ValueError
                date(int(value[4:]), int(value[:2]), int(value[2:4]))
            except ValueError:
                warning.configure(text="Enter a valid production date as MMDDYYYY.")
                return
            number = serial.get().strip()
            if len(number) > 8 or not number.isascii() or not number.isprintable():
                warning.configure(text="Use up to eight printable ASCII characters for the serial.")
                return
            dialog.destroy()
            params = dict(data["quickcal"]["settings"], production_date=value)
            if number:
                params["serial_number"] = number
            self._request(params, lambda result: show_text(
                self, "Setup preview", _setup_report(result), "setup-preview.txt"))

        ttk.Button(area, text="Preview setup", style="Accent.TButton", command=submit).pack(side="right")
        ttk.Button(area, text="Cancel", command=dialog.destroy).pack(side="right", padx=8)
