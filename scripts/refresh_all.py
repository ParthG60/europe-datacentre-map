"""Run the full EU pipeline: 01 -> 02 -> 03 -> 04 -> 05 -> 06 -> 07. Each step logs to logs/<script>.log.

Stops at the first failing step; 07 exits non-zero on hard audit failure.
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = ["01_seed_eu_pipeline", "02_collect_opposition_news", "03_spatial_reality_checks",
         "04_collect_operational_eu", "05_fiscal_capture_matrix", "06_build_eu_bundle", "07_audit_checks"]


def main():
    (ROOT / "logs").mkdir(exist_ok=True)
    for step in STEPS:
        log = ROOT / "logs" / f"{step}.log"
        print(f"-> {step}", flush=True)
        with log.open("w") as fh:
            rc = subprocess.run([sys.executable, str(ROOT / "scripts" / f"{step}.py")], stdout=fh, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            print(f"   FAILED (exit {rc}); see {log.relative_to(ROOT)}")
            sys.exit(rc)
    print("ALL STEPS OK")


if __name__ == "__main__":
    main()
