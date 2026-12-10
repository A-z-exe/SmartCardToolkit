# -*- coding: utf-8 -*-
"""pytest root config: ensure the repo root is importable so the tests can do
   `import cardlib` / `import carddb` regardless of the launch directory."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
