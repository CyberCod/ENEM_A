"""
Standalone device wizard - runs without loading ENEM's heavy ML modules.
Use this when main.py hangs before showing the wizard.

Run: python -u run_wizard_only.py
     ( -u = unbuffered output, so you see progress immediately )
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("Starting device wizard (no heavy ML imports)...", flush=True)

from wizard import run_wizard

config = run_wizard()
print(f"Wizard complete. Config saved: {config}", flush=True)
