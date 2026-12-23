"""Northstar Tide Week entrypoint.

The live paper bot runs on our machine (bot.py); the sandbox only
needs the bind receipt, copied unchanged to the output folder.
"""
from pathlib import Path
import os
import shutil


def main():
    here = Path(__file__).resolve().parent
    target_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR")
                      or os.environ.get("OUTPUT_DIR") or "/output")
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(here / "PREDICTED.json", target_dir / "PREDICTED.json")


if __name__ == "__main__":
    main()
