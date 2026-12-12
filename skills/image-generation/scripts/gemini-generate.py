#!/usr/bin/env python3
"""
Compatibility wrapper: gemini-generate.py now runs imagegen.py, the multi-provider generator in
this folder, pinned to Gemini. Every original flag still works (--prompt, --prompt-file, --image,
--output, --aspect-ratio, --size, --resize, --then, --output-then), and the newer imagegen.py
flags (--tier, --variants, --svg, --transparent, --upscale ...) are accepted too.

The default model is now Nano Banana 3 (gemini-nano-banana-3). Prefer calling imagegen.py directly.
"""

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "imagegen.py")

if __name__ == "__main__":
    args = sys.argv[1:]
    if not any(a == "--provider" or a.startswith("--provider=") for a in args):
        args = ["--provider", "gemini"] + args
    sys.argv = [TARGET] + args
    runpy.run_path(TARGET, run_name="__main__")
