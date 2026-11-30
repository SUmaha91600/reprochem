"""Build Group<number>_ReproChem.zip for Blackboard: 00_INFO.txt and the techniques sheet first, then every tracked file.

    uv run python scripts/handin/build.py        # refresh 00_INFO.txt, TEAM.md, techniques sheet
    uv run python scripts/handin/make_zip.py     # writes ../Group<number>_ReproChem.zip next to the repository

Only files tracked by git go in, so .env, the papers (data/papers/) and the model weights
(adapters/, models/) never do. The group number is read from team.yaml.
"""
from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SECRETS = (".env", "groq.txt", "hugging.txt")
SHEET = "docs/Project_techniques_sheet_Group12.docx"   # the teacher's template, filled in
AT_ROOT = ("00_INFO.txt", SHEET)


def tracked_files() -> list[str]:
    """Every file git tracks, in a stable order."""
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return sorted(f for f in out.splitlines() if f)


def main() -> None:
    """Write the zip and print its path and size."""
    team = yaml.safe_load((ROOT / "team.yaml").read_text())
    group = str(team["group"])
    if not group.isdigit():
        raise SystemExit("Fill team.yaml -> group with the group number first (e.g. 05).")
    files = tracked_files()
    # ── SAFEGUARD S17 · nothing secret in the hand-in archive (LLM02) ── tested by: this check
    #    A secret file name in the tracked list stops the build.
    leaked = [f for f in files if Path(f).name in SECRETS]
    if leaked:
        raise SystemExit(f"Refused: secret files are tracked: {leaked}")
    name = f"Group{group}_{team['project']}"
    out = ROOT.parent / f"{name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in AT_ROOT:                                     # the first files of the zip, at its root
            z.write(ROOT / f, Path(f).name)
        for f in files:
            if f not in AT_ROOT:
                z.write(ROOT / f, f"{name}/{f}")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(files)} files)")


if __name__ == "__main__":
    main()
