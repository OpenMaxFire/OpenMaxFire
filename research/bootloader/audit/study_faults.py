"""Run seven existing blank-image fault and timing tests on the temporary study.
Test-only changes to module bindings are confined to this process.
"""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import defaultTestLoader, TextTestRunner, TestSuite
import subprocess, sys
from tests import test_omf_loader as faults, test_omf_timing as timing
from tools import omf_protocol as protocol
from recovery_trials import study_source

if __name__=="__main__":
    with TemporaryDirectory() as d:
        source=Path(d)/"study.asm"
        source.write_text(study_source())
        subprocess.run(["gpasm","-q",str(source)],check=True,cwd=d)
        faults.LOADER=timing.HEX=source.with_suffix(".hex")
        # These tests start with no committed application and never commit.
        # All HELLO replies must therefore report recovery.
        protocol.IDENT=0x52
        cases=TestSuite(defaultTestLoader.loadTestsFromModule(m) for m in (faults,timing))
        outcome=TextTestRunner(verbosity=2,stream=sys.stdout).run(cases)
        assert outcome.wasSuccessful() and outcome.testsRun==7
