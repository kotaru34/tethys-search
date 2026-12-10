#!/usr/bin/env python3
"""Existing toolkit shell entry point; no new process kept running."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/"src"))
from tethys_remote.toolkit import main
if __name__=="__main__":
    sys.exit(main())
