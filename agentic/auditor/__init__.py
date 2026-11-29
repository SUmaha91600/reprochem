"""ReproChem Auditor: audits the computational protocol of a chemistry report.

Modules, one job each:
    settings     config.yaml `auditor` section, environment for the local student
    extraction   protocol card with the local student (app/pipeline.py)
    rules/       metal detector, text checks, general and metal rules, sourced
    corpus       BM25 search over the corpus for protocols of similar systems
    check        the write tool: small PySCF check behind the cost gate
    policy       order of tools, approval, budgets, internal documents
    tools        LangChain tools, through the MCP server (server.py)
    graph        the LangGraph agent
    tracing      Langfuse callbacks and the local trace of each run
"""
