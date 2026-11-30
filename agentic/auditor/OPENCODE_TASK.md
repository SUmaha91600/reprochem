# S8 · The change asked to OpenCode, and how to review it

Run from the repository root (OpenCode reads `AGENTS.md` and `opencode.jsonc`):

```bash
opencode
```

Model: `openrouter/openai/gpt-oss-120b`, pinned to Groq in `opencode.jsonc` (the Auditor's evaluation route).
Connect it once with `/connect` → OpenRouter, and paste the key into OpenCode's prompt, never into the chat or a
file of the repository. OpenRouter is paid per token: its Activity page shows the cost and the provider of each call.

## First: the MCP server over stdio

`opencode.jsonc` starts `server.py` as a local MCP server (stdio, read tools only). In OpenCode:

> List the tools of the reprochem MCP server, then call reprochem_search_protocols with the query
> "Ru(II) complex LANL2DZ basis" and metal "Ru", and show me the passage ids.

Expected: parse_document, extract_method_card, audit_protocol, search_protocols, and no write tool;
passages 2311.01704#17, #39 and #12 (checked on 30 Nov with the same command and an MCP client).
Start OpenCode from a terminal where `uv run` works: the server inherits OpenCode's environment,
and without `UV_PROJECT_ENVIRONMENT` uv falls back to the repository's old `.venv`.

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

## Result (30 Nov)

Run by Mahadevan Sutharsan with OpenCode 1.19.6. `/init` rewrote `AGENTS.md` and replaced the 8 rules: rejected, file restored. The plan (6 steps) was changed to use `pytest.mark.parametrize`; the one edit, `agentic/auditor/tests/test_check.py`, passed the first four checks above. 29 tests pass. Commit c32408a; its message carries no review notes, which are in the result file instead. Details: `agentic/results/opencode_review.json`.
