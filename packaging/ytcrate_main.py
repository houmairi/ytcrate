"""The app's entry script for PyInstaller (a script inside the package would not import it)."""
import sys

from ytcrate.__main__ import run

run(sys.argv[1:])
