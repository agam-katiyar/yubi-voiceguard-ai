import subprocess
import sys


def test_finite_demo():
    r = subprocess.run([sys.executable, "-m", "scripts.demo"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "12 sample outcomes and ledger records verified" in r.stdout
