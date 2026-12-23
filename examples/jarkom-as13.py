#!/usr/bin/env python3
"""Lab kelompok Jarkom TIF: AS 13. Dibuat oleh pasang.py."""

import functools
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from jarkom_topologi import build_as
from mniplab import parse_lab_args, run_lab

build_network = functools.partial(build_as, 13)

if __name__ == '__main__':
    args = parse_lab_args('Jarkom TIF: AS 13')
    run_lab(build_network(), enable_web=args.enable_web, web_host=args.web_host,
            web_port=args.web_port, log_level=args.log_level)
