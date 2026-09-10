#!/usr/bin/env python3
"""One-shot RTS reset timing test for the current bench cable.

Print separate port-open, 100 ms pulse, release, and port-close markers.
No serial payload bytes are transmitted. Markers describe software requests,
not measured pin voltages; port opening and closing can also transition RTS.

Historical, unqualified bench artifact: this really opens the named adapter
and toggles RTS when executed. The owner observed unintended resets at USB/
port events too. Do not treat it as an offline test or a flashing procedure;
see research/live/2026-09-09-isolated-cable/README.md before any later reuse.
"""

import time

import serial


PORT = "/dev/serial/by-id/usb-FTDI_TTL-232R-5V-WE_ABBAUPPN-if00-port0"


def main() -> None:
    started = time.monotonic()

    def mark(message: str) -> None:
        print(f"{time.monotonic() - started:5.1f}s  {message}", flush=True)

    connection = serial.Serial(
        port=None, baudrate=9600, timeout=0.1, exclusive=True
    )
    connection.rts = False
    connection.dtr = False
    connection.port = PORT

    try:
        mark("OPENING PORT - RTS requested inactive")
        connection.open()
        time.sleep(5)

        mark("PULSE START - requesting RTS LOW")
        try:
            connection.rts = True
            time.sleep(0.100)
        finally:
            connection.rts = False

        mark("PULSE RELEASED - keeping port open for 15 seconds")
        time.sleep(15)
    finally:
        if connection.is_open:
            try:
                connection.rts = False
            finally:
                connection.close()
                mark("PORT CLOSED")


if __name__ == "__main__":
    main()
