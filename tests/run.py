"""Run every test in its own process: Contour uses Qt 6, Krita uses Qt 5."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    failed = []
    for path in sorted(Path(__file__).parent.glob("test_*.py")):
        print(f"== {path.name}", flush=True)
        if subprocess.run([sys.executable, str(path)]).returncode:
            failed.append(path.name)
    print("FAILED: " + ", ".join(failed) if failed else "All tests passed")
    sys.exit(bool(failed))
