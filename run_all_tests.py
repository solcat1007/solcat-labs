#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run unit tests and CLI smoke checks across all 8 consolidated labs without modifying archived subdirectories."""

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent / "labs"

CLI_SMOKES = {
    "solcat-automata-studio": ["automata_engine.py", "--equiv", "(a|b)*", "(a*b*)*"],
    "solcat-bayes-net": ["bayes_engine.py", "--net", "simpson_paradox", "--query", "Recovery", "--do", "Treatment=Drug"],
    "solcat-csp-vis": ["csp_engine.py", "--problem", "n_queens_8", "--compare"],
    "solcat-expert-mcp": ["-m", "solcat_mcp.server", "--easter"],
    "solcat-kb-audit": ["kb_audit.py", "--format", "json", "samples/clean_pc.kb.json"],
    "solcat-petri-lab": ["petri_engine.py", "--model", "dining_philosophers_deadlock"],
    "solcat-rete-viz": ["rete_engine.py", "--bench"],
    "solcat-sat-lab": ["sat_solver.py", "--easter"],
}


def main() -> int:
    labs = sorted(d for d in ROOT.iterdir() if d.is_dir())
    assert len(labs) == 8, f"Expected 8 labs, found {len(labs)}"

    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    for lab_dir in labs:
        name = lab_dir.name
        print(f"=== TESTING {name} ===", flush=True)
        p = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
            cwd=lab_dir,
            env=env,
        )
        if p.returncode != 0:
            return p.returncode

        smoke = CLI_SMOKES.get(name)
        if smoke:
            cmd = [sys.executable, "-B"] + smoke
            p2 = subprocess.run(cmd, cwd=lab_dir, env=env, stdout=subprocess.DEVNULL)
            if p2.returncode != 0:
                return p2.returncode

    print(f"\nALL {len(labs)} LABS PASSED UNIT TESTS + CLI SMOKES.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
