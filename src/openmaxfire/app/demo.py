"""Illustrative, accelerated sensor model for the local simulator only.

The API's simulated controller handles the actual button and settings requests.
The sensor curves, feed cadence, timer progression and flue samples here are
examples for the display. They cannot predict appliance performance or safety.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from math import exp, sin
from time import monotonic
from typing import Callable

from ..configuration import ConfigurationImage
from ..individualization import preview_quickcal, quickcal_settings
from ..profiles import ControllerProfile
from ..simulator import SimulatedController, default_eeprom


@dataclass(frozen=True)
class DemoInputs:
    fuel: str = "B"
    thermostat_demand: bool = True
    door_open: bool = False
    drawer_open: bool = False
    fan_trim: int = 128
    feed_trim: int = 128

    def __post_init__(self):
        if self.fuel not in ("A", "B"):
            raise ValueError("Choose fuel A or B")
        if not all(type(v) is bool for v in (self.thermostat_demand, self.door_open, self.drawer_open)):
            raise ValueError("Door, drawer and thermostat inputs must be booleans")
        if not all(type(v) is int and 0 <= v <= 255 for v in (self.fan_trim, self.feed_trim)):
            raise ValueError("Trim inputs must be integers from 0 to 255")


class DemoController(SimulatedController):
    def __init__(self, profile: ControllerProfile, clock: Callable[[], float] = monotonic):
        self.early = profile.data_format == 4
        self.state, self.selection = (0x0C, 0x0B) if self.early else (0x09, 0x14)
        # Seed editable 5.x fields in range so restoring the original backup works.
        image = ConfigurationImage(default_eeprom(profile))
        if not self.early:
            forms = preview_quickcal(image, profile, quickcal_settings(model=0))
            image = image.with_edits({**forms.fuel_a.values, **forms.fuel_b.values})
        super().__init__(
            profile, allow_writes=True, eeprom=image.raw, telemetry={self.state: 0x43, self.selection: 3},
        )
        self.inputs = DemoInputs()
        self.clock = clock
        self.start = clock()
        self.virtual_seconds = None
        self._ignition = self._door = self._drawer = None
        self._last = 0.0
        self._ash = 4540
        self._cycle_fraction = 0.0
        self._board = 37.0
        self._tc = 110.0
        self._history = [112, 110, 108, 105, 107, 111, 109, 110]
        self._index = 7
        self.panel_led_mask = 0
        self._cold_fixture = False

    def service_restart(self, settings: bytes, patch: int):
        """Install the virtual service fixture only after a simulated flash."""
        self.registers.update({("A", i): b for i, b in enumerate(settings)})
        self.registers["C", 0xF0], self.registers["C", 0xF1] = (0x4F, 0xA1) if patch else (0, 0)
        self.telemetry[self.state] = 0x20
        self._cold_fixture = True
        self._board, self._tc = 21, 5
        self._sample(0)

    def service_cold(self):
        """Simulation only. Ordinary Off and a single low reading are insufficient."""
        t = self.telemetry
        board, tc, fan, blower = (1, 2, 6, 7) if self.early else (0, 1, 4, 6)
        return (self._cold_fixture and t[self.state] == 0x20 and not self.inputs.door_open
                and not self.inputs.drawer_open and 1 <= t[board] <= 21 and 1 <= t[tc] <= 6
                and not t[fan] and not t[blower] and not self.registers["C", 5]
                and not self.registers["C", 3] & 1)

    def image(self) -> ConfigurationImage:
        return ConfigurationImage(bytes(self.registers["A", i] for i in range(256)))

    def configure(self, params: dict) -> None:
        if params.keys() - asdict(self.inputs).keys():
            raise ValueError("Unknown simulator input")
        inputs = replace(self.inputs, **params)
        elapsed = self.clock() - self.start
        self._sample(elapsed)  # Advance under the previous inputs first.
        self.inputs = inputs
        self._sample(elapsed)

    def handle(self, command: bytes) -> bytes:
        if command != b"CR00":
            result = super().handle(command)
            if self.telemetry[self.state] != 0x20:
                self._cold_fixture = False
            return result
        # Emit auxiliary controller responses along with the normal T sweep.
        # They are never requests sent to a serial port.
        elapsed = self.virtual_seconds
        auxiliary = self._sample(self.clock() - self.start if elapsed is None else elapsed)
        response = super().handle(command)
        return auxiliary + response if response else response

    def _operate(self, elapsed: float, setback: int) -> tuple[int, bool]:
        t = self.telemetry
        family = t[self.state] & 0x70
        if family == 0x30:
            if self._ignition is None:
                self._ignition = elapsed
            step = int((elapsed - self._ignition) / 2)
            if step < 4:
                t[self.state] = 0x30 + step
                return 1, True
        self._ignition = None
        if family not in (0x30, 0x40):
            return 0, False
        selected = (t[self.selection] & 7) + 1
        demand = self.inputs.thermostat_demand
        level = selected if demand else min(selected, setback)
        t[self.state] = (0x40 if demand else 0x48) + level - 1
        return level, False

    def _sample(self, elapsed: float) -> bytes:
        dt = max(0, elapsed - self._last)
        self._last = elapsed
        inputs, t = self.inputs, self.telemetry
        bank = f"fuel_{inputs.fuel.lower()}."
        fields = self.image().decoded()
        setback = fields.get(bank + "thermostat_heat_level", 1) if self.profile.data_format == 7 else 1
        level, starting = self._operate(elapsed, max(1, min(8, setback)))
        selected = (t[self.selection] & 7) + 1
        self._door = (elapsed if self._door is None else self._door) if inputs.door_open else None
        self._drawer = (elapsed if self._drawer is None else self._drawer) if inputs.drawer_open else None
        door_ticks = min(255, int((elapsed - self._door) * 3)) if self._door is not None else 0
        drawer_ticks = min(255, int((elapsed - self._drawer) * 3 / 16)) if self._drawer is not None else 0
        warning = (8 if inputs.door_open else 0) | (16 if drawer_ticks >= 225 else 0)
        # The 5.x guide shows a cumulative bar for selected heat. The owner
        # guide describes blinking during thermostat setback.
        blink = int(elapsed / 1.5) % 2
        bar = (1 << selected) - 1 if level else 0
        self.panel_led_mask = 0 if blink and (warning or not inputs.thermostat_demand) else warning or bar

        # Illustrative response to bank edits and raw ADC knobs. Format 04
        # exposes raw trims only, never BixCheck's later percentage conversion.
        def setting(name: str, default: int) -> int:
            return fields.get(f"{bank}{name}.level_{level}", default) if not self.early else default

        fan_scale = setting("fan", 100) / 100
        feed_scale = setting("feed", 100) / 100
        if not self.early:
            fan_scale *= 0.7 + 0.6 * inputs.fan_trim / 255
            feed_scale *= 0.7 + 0.6 * inputs.feed_trim / 255
        drift = sin(elapsed / 7) + 0.4 * sin(elapsed / 2)
        self._board += (25 + 3 * level - self._board) * (1 - exp(-dt / 45))
        self._tc += (22 + 22 * level - self._tc) * (1 - exp(-dt / 12))
        board, points = round(self._board + 1.8 * drift), round(self._tc + 6 * drift)
        if t[self.state] != 0x20:
            self._cold_fixture = False
        if self._cold_fixture:
            board, points = 21, 5
        target = min(148, round((62 + 8 * level) * fan_scale)) if level else 0
        fan = min(150, max(0, round(target + 3 * drift + 2 * sin(elapsed)))) if target else 0
        convection = min(100, max(0, round(25 + (points - 50) * 0.625))) if level else 0
        table = 120 * (16 - level) if level else 0
        cycle = min(65535, max(480, round(table / feed_scale))) if table and feed_scale else 0
        on = 360 if cycle else 0
        if cycle:
            count, self._cycle_fraction = divmod(self._cycle_fraction + dt * 120 / cycle, 1)
            increment = max(1, setting("ash_increment", 10))
            self._ash = min(65535, self._ash + int(count) * increment)
            for _ in range(min(8, int(count))):
                self._index = (self._index + 1) % 8
                self._history[self._index] = points
        else:
            self._cycle_fraction = 0
        feeding = bool(cycle and self._cycle_fraction * cycle < on)
        raw_on = on // 2 if self.early else on
        self.registers.update({
            ("C", 2): (4 if inputs.fuel == "A" else 0) | (16 if feeding else 0)
                      | (32 if inputs.door_open else 0) | (64 if inputs.drawer_open else 0),
            ("C", 3): (self.registers["C", 3] & ~1) | int(feeding),
            ("C", 4): board, ("C", 5): fan,
            ("C", 6): 3 if inputs.thermostat_demand else 7,
            ("C", 7): raw_on >> 4,
            ("C", 9): inputs.fan_trim, ("C", 10): inputs.feed_trim,
        })

        def pair(index, value):
            t[index], t[index + 1] = divmod(value, 256)

        if self.early:
            # Feeding a steady level bar into T08 would mislabel it as a fault.
            t.update({1: board, 2: points, 3: inputs.fan_trim, 4: inputs.feed_trim,
                      6: fan, 7: convection, 8: warning if not blink else 0,
                      0x0A: t[self.state] & 7})
            pair(0x0D, self._ash)
            pair(0x10, raw_on)
            pair(0x12, cycle - on)
            return b""

        t.update({
            0: board, 1: points, 2: inputs.fan_trim, 3: inputs.feed_trim,
            4: fan, 5: round(fan * 1.3), 6: convection, 7: self.panel_led_mask,
            0x12: 0, 0x13: warning, 0x15: 64 if starting else 0,
            0x16: door_ticks, 0x17: drawer_ticks, 0x18: target, 0x19: 20,
        })
        if self.profile.telemetry_last_periodic >= 0x1E:
            t[0x1E] = 12
        pair(0x0A, self._ash)
        pair(0x0C, 160 * fields[bank + "ash_dump_target_percent"])
        pair(0x0E, on)
        pair(0x10, cycle - on)
        pair(0x1A, table)
        pair(0x1C, cycle)
        # DW07 is a low-temperature count on 2.71. DW0D and DW0E have no
        # identified producer. Leave the warning history absent in this demo.
        timer = 0 if self.profile.firmware_minor == 0x71 else round((1 - self._cycle_fraction) * 30)
        values = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: self._index,
                  6: max(self._history), 7: timer, 8: 22, 0x0C: 0, 0x0F: 0}
        for n in range(1, 9):
            i = (self._index + n) % 8
            values[0x18 + i] = self._history[i]
        return b"".join(f"DW{address:02X}{value:02X}\n".encode("ascii") for address, value in values.items())
