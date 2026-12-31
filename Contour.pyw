"""Start Contour from the project folder without installing it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from contour.app import main

if __name__ == "__main__":
    main()
