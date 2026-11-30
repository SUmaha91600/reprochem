# S7 · n8n workflow with human approval of the write tool

`reprochem_audit_approval.json` (exported workflow, n8n 2.47.7):

```
POST /webhook/reprochem-audit {paper_id, check?}
  -> MCP Client: audit_protocol (read)            http://127.0.0.1:18766/mcp
  -> Code: summarise the findings, propose the check (water by default)
  -> Respond to Webhook: findings + approve / refuse links
  -> Wait: resumes only when the reviewer opens one of the links
  -> Code: approval gate (?approve=yes)
  -> Filter: approved?
  -> MCP Client: run_check (write)
```

The approve link is the Wait node's resume URL: n8n generates it per execution, so only the person who
received the findings can resume this run. Without `?approve=yes`, the filter stops the workflow and
nothing runs.

## Not done: an app action

S7 asks for one trigger and one app action. The workflow has the trigger (the webhook) and no app action:
the approve and refuse links come back in the webhook's answer, and nothing is sent by e-mail or chat. Sending
them by e-mail needs an SMTP or Gmail credential in n8n and a live test, which we did not do.

## Run it

```bash
# 1. the MCP server over HTTP, with the write tool (the n8n workflow is the approval step); port 18766
uv run python server.py --http --allow-write

# 2. n8n 2.47.7 needs Node.js >= 24: run it with a pinned Node through npx, on the laptop only
cd ~/.local/n8n-2.47.7
export N8N_USER_FOLDER=$HOME/.local/n8n-data N8N_HOST=127.0.0.1 N8N_LISTEN_ADDRESS=127.0.0.1 N8N_PORT=5678
npx -y node@24.22.2 ./node_modules/n8n/bin/n8n start

# 3. import and publish the workflow
npx -y node@24.22.2 ./node_modules/n8n/bin/n8n import:workflow --input=<repo>/agentic/auditor/n8n/reprochem_audit_approval.json
npx -y node@24.22.2 ./node_modules/n8n/bin/n8n list:workflow          # gives the id
npx -y node@24.22.2 ./node_modules/n8n/bin/n8n publish:workflow --id=<id>

# 4. test: audit, then open the approve or the refuse link of the answer
curl -s -X POST http://127.0.0.1:5678/webhook/reprochem-audit -H 'Content-Type: application/json' \
  -d '{"paper_id": "2311.01704", "check": {"functional": "B3LYP", "basis": "def2-SVP", "charge": 0, "multiplicity": 1, "smiles": "O", "dispersion": "D3(BJ)"}}'
```

Install (once): `npm install n8n@2.47.7` in `~/.local/n8n-2.47.7`, with Python 3.11 for node-gyp
(`npm_config_python=$(uv python find 3.11)`; Python 3.14 fails on `isolated-vm`), then rebuild the native
module for Node 24: `npx -y -p node@24.22.2 -c "npm rebuild isolated-vm"` (built for Node 22, n8n stops with
"IsolatePool failed to create any bridges").

## Tested live on 30 November (`agentic/results/n8n_test.json`)

- Audit of 2311.01704 in 24 s: G3 and G4 with their sources, the LANL2DZ card warning, the approve and refuse links.
- Approved: run_check accepted and converged on water; dispersion not evaluated on macOS, said in the output.
- Refused: "Refused by the reviewer: run_check was not called, nothing was run"; 0 calls reached the MCP server; the approve link opened afterwards answers 409.
- Two bugs found and fixed during the test: the links had two `?` (the resume URL already carries `?signature=`), and a refusal ended on n8n's "No item to return was found" (a Filter node replaced by an IF with a "Refused" branch).
