#!/usr/bin/env python3
"""Compatibility wrapper: the generator ships inside the image-generation skill as
skills/image-generation/scripts/imagegen.py (multi-provider). This runs it pinned to Gemini,
passing all arguments through."""

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "..", "skills", "image-generation", "scripts", "gemini-generate.py")

sys.argv[0] = TARGET
runpy.run_path(TARGET, run_name="__main__")
