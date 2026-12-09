#!/usr/bin/env python3
"""RepoGuide first-run setup: python setup.py

Thin launcher for the real wizard in backend/scripts/setup_wizard.py so a new
user can run one command from the repo root right after downloading.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

from scripts.setup_wizard import main

if __name__ == "__main__":
    main()
