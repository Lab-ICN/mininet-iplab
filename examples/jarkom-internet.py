#!/usr/bin/env python3
"""Lab pengajar Jarkom TIF: Tier1, Stub, dan IXP untuk semua kelompok."""

import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AKAR / 'topologies'), str(AKAR)]

from jarkom_topologi import build_internet as build_network
from mniplab import parse_lab_args, run_lab

if __name__ == '__main__':
    args = parse_lab_args('Jarkom TIF: Internet')
    run_lab(build_network(), enable_web=args.enable_web, web_host=args.web_host,
            web_port=args.web_port, log_level=args.log_level)
