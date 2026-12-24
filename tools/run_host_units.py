#!/usr/bin/env python3
"""Run blank-line-separated shell units from stdin in parallel; exit 1 if any fails."""
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor


def run(unit: str) -> tuple[int, str, float]:
    start = time.monotonic()
    # One directory per unit, so units cannot depend on each other's outputs.
    with tempfile.TemporaryDirectory(prefix='passport-host.') as directory:
        result = subprocess.run(['bash', '-euo', 'pipefail', '-c', unit],
                                env=dict(os.environ, test_dir=directory), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return result.returncode, result.stdout.decode(errors='replace'), time.monotonic() - start


units = [unit.strip() for unit in sys.stdin.read().split('\n\n') if unit.strip()]
if not units:
    sys.exit('ERROR: no host test units on stdin')
failed = []
with ThreadPoolExecutor(os.cpu_count()) as pool:
    for unit, (code, output, seconds) in zip(units, pool.map(run, units)):
        print(output, end='', flush=True)
        if code:
            failed.append(unit)
            print(f'FAILED (exit {code}, {seconds:.1f}s):\n{unit}\n', flush=True)
if failed:
    print(f'Host regression tests: {len(failed)} of {len(units)} units FAILED')
    sys.exit(1)
print(f'Host regression tests: PASS ({len(units)} units)')
