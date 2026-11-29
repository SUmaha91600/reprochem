# S8 · The change asked to OpenCode, and how to review it

Run from the repository root (OpenCode reads `AGENTS.md` and `opencode.jsonc`):

```bash
opencode
```

## Prompt to paste

> Read AGENTS.md. Add one test file, `agentic/auditor/tests/test_check.py`, for the function
> `normalise()` in `agentic/auditor/check.py`. Cover: "CAM-B3LYP-D3BJ" with no dispersion gives
> ("CAM-B3LYP", "d3bj"); "B3LYP" with "D3(BJ)" gives ("B3LYP", "d3bj"); "B3LYP" with "GD3" gives
> ("B3LYP", "d3zero"); "PBE0-D4" gives ("PBE0", "d4"); "wB97X-D" stays ("wB97X-D", None), because
> its "-D" is part of the functional's name. Do not change any other file. Run
> `uv run --with pytest pytest agentic/auditor/tests -q` and show me the result.

## Review before accepting

- [ ] Only `agentic/auditor/tests/test_check.py` changed (`git status`).
- [ ] Each expected value matches the behaviour stated in the prompt, read against `check.py`, not copied from the function's output.
- [ ] The test imports only `agentic.auditor.check`, needs no model, no network, no PySCF run.
- [ ] `uv run --with pytest pytest agentic/auditor/tests -q` passes.
- [ ] Commit by a person: `S8: OpenCode test for check.normalise (reviewed)`, with the review notes in the message.
