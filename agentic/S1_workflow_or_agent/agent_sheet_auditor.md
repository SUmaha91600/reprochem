# ReproChem Auditor · Workflow or agent? Five real requests

| # | Request | Decision | Justification (one sentence) | Level | Safeguards | Checklist agrees |
|---|---|---|---|---|---|---|
| 1 | Give me the 7 settings of report 2202.02370 with their citations, and flag any missing charge or multiplicity. | **Workflow (prompt chaining)** | Extraction then one fixed check on two fields: code fixes the steps, and the gold set scores the output. | 1 · Workflow | none | yes |
| 2 | Audit the protocol of report 2311.01704 (Ru(II) complexes): is the metal treated correctly? | **Workflow (routing)** | A deterministic metal detector routes the card to the general rules or to the general plus metal rules, so the path is known as soon as the document is read. | 1 · Workflow | none | yes |
| 3 | Audit report 2305.07227 (iron-sulfur cluster of nitrogenase). For every finding, tell me what protocols similar systems in our corpus use, with citations. | **Agent (agentic RAG with query rewriting)** | Which searches to run depends on which rules fail, and a search that returns nothing useful has to be rewritten, so the number of steps is unknown in advance. | 3 · Agent loop | none | yes |
| 4 | Audit the Ir(III) emitter protocol of report 2111.04169, propose a cited fix, and after I approve, run a small PySCF check of the fixed protocol. | **Agent (agent loop with human approval)** | The fix depends on the findings and on what the corpus shows, and the PySCF run uses compute, so the loop stops for approval before the write tool. | 3 · Agent loop | human approval before write or costly actions | yes |
| 5 | My spin-state gap for the Fe(PDI) catalyst disagrees with report 2201.06514: which choices of their protocol could explain it? | **Agent (read-only diagnosis loop)** | Each check (functional and exact exchange, spin state stated, basis, dispersion) depends on the previous one, every step only reads, and a person judges the answer. | 3 · Agent loop | keep a human in the loop to judge success | yes |

## Checklist answers (S1 deck, "When not to build an agent")

| # | Are the steps unknown until you see the task? | Does it need fresh data or actions in other systems? | Is a wrong step cheap and easy to undo? | Can you afford 10x the cost and latency of one call? | Can you check success automatically? |
|---|---|---|---|---|---|
| 1 | no | yes | yes | yes | yes |
| 2 | no | yes | yes | yes | yes |
| 3 | yes | yes | yes | yes | yes |
| 4 | yes | yes | no | yes | yes |
| 5 | yes | yes | yes | yes | no |
