"""Five real requests a computational chemistry team would send to the ReproChem Auditor.

The Auditor reads a chemistry report, extracts its protocol card (7 settings,
each cited), checks it against sourced rules (general rules on every document,
metal rules when the document has a metal centre), searches the corpus for the
protocols used on similar systems, and runs a small PySCF check only after a
person approves it.

The paper ids are real documents of the corpus (data/corpus_manifest.csv),
standing in for the private reports of a pharma team.
"""
from workflow_or_agent import Request

REQUESTS = [
    Request(
        text="Give me the 7 settings of report 2202.02370 with their citations, and flag any "
             "missing charge or multiplicity.",
        steps_unknown=False, needs_tools=True, cheap_mistakes=True, afford_cost=True, auto_check=True,
        decision="workflow", pattern="prompt chaining",
        justification="Extraction then one fixed check on two fields: code fixes the steps, and the "
                      "gold set scores the output."),
    Request(
        text="Audit the protocol of report 2311.01704 (Ru(II) complexes): is the metal treated "
             "correctly?",
        steps_unknown=False, needs_tools=True, cheap_mistakes=True, afford_cost=True, auto_check=True,
        decision="workflow", pattern="routing",
        justification="A deterministic metal detector routes the card to the general rules or to the "
                      "general plus metal rules, so the path is known as soon as the document is read."),
    Request(
        text="Audit report 2305.07227 (iron-sulfur cluster of nitrogenase). For every finding, "
             "tell me what protocols similar systems in our corpus use, with citations.",
        steps_unknown=True, needs_tools=True, cheap_mistakes=True, afford_cost=True, auto_check=True,
        decision="agent", pattern="agentic RAG with query rewriting",
        justification="Which searches to run depends on which rules fail, and a search that returns "
                      "nothing useful has to be rewritten, so the number of steps is unknown in advance."),
    Request(
        text="Audit the Ir(III) emitter protocol of report 2111.04169, propose a cited fix, and after "
             "I approve, run a small PySCF check of the fixed protocol.",
        steps_unknown=True, needs_tools=True, cheap_mistakes=False, afford_cost=True, auto_check=True,
        decision="agent", pattern="agent loop with human approval",
        justification="The fix depends on the findings and on what the corpus shows, and the PySCF run "
                      "uses compute, so the loop stops for approval before the write tool."),
    Request(
        text="My spin-state gap for the Fe(PDI) catalyst disagrees with report 2201.06514: which "
             "choices of their protocol could explain it?",
        steps_unknown=True, needs_tools=True, cheap_mistakes=True, afford_cost=True, auto_check=False,
        decision="agent", pattern="read-only diagnosis loop",
        justification="Each check (functional and exact exchange, spin state stated, basis, dispersion) "
                      "depends on the previous one, every step only reads, and a person judges the answer."),
]
