"""Exercise the installed entry point or portable ZIP with no installed IPE or devices."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    command = [sys.executable, "-I", "-S", str(Path(sys.argv[1]).resolve())] if sys.argv[1:] else ["openmaxfire"]
    with TemporaryDirectory() as tmp:
        home = Path(tmp)
        install = home / "Microchip Tools" / "v6.20"
        launcher = install / "mplab_platform" / "mplab_ipe" / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, APPDATA=tmp, XDG_CONFIG_HOME=tmp,
                   OPENMAXFIRE_IPECMD=str(launcher))

        def run(*args, expected=0):
            proc = subprocess.run([*command, "--simulate", *args], cwd=tmp, env=env,
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
            if proc.returncode != expected:
                raise RuntimeError(f"{args} returned {proc.returncode}: {proc.stderr}")
            return proc

        run("status", "--json")
        run("service", "info", "--json")
        # The image path accepts files without any connection flags.
        original = home / "partial.hex"
        original.write_bytes(b":00000001FF\n")
        inspect = subprocess.run([*command, "image", "inspect", str(original), "--json"],
                                 cwd=tmp, env=env, capture_output=True, check=True,
                                 stdin=subprocess.DEVNULL, timeout=30)
        result = json.loads(inspect.stdout)
        if result["hardware_verified"] or not result["source"]["blockers"]:
            raise RuntimeError("Incomplete input passed a physical check")
        del env["OPENMAXFIRE_IPECMD"]
        launcher.parent.mkdir(parents=True)
        launcher.touch(mode=0o700)  # No programmer process is run during setup or simulation.
        run("service", "setup-pickit", "--directory-path", str(install))
        location = json.loads(run("service", "setup-pickit", "--json").stdout)["pickit"]
        if not location["found"] or str(launcher) not in location["message"]:
            raise RuntimeError("The IPE choice did not persist")
        run("status", "--brief")
        run("checkout", "simulate", "--apply")


if __name__ == "__main__":
    main()
