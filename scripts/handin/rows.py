"""The rows of the techniques sheet (Project_techniques_sheet.docx), filled from the result files.

Each row: key (owner in team.yaml), technique, used, parameters, where, result.
Numbers come from figures_source.py; text that holds no number is written here.
"""
from __future__ import annotations


def genai_rows(n: dict) -> list[tuple]:
    """Generative AI course rows."""
    return [
        ("model_and_provider", "Model and provider", "Yes",
         "Student Qwen3-1.7B, 4-bit, + LoRA, local (MLX); teacher Claude (desktop app, 840 labels)",
         "app/pipeline.py, config.yaml", f"correct field {n['acc_lora']} (base {n['acc_base']}, teacher {n['acc_teacher']}); {n['sec_per_paper']} s per paper"),
        ("prompting", "Prompting", "Yes",
         "system prompt per field, passages in <sources>, NOT_FOUND rule, value copied verbatim; /no_think",
         "prompts/extract_v2.txt", f"invented value on absent fields {n['halluc_lora']} (base {n['halluc_base']})"),
        ("sampling_structured_output", "Sampling and structured output", "Yes",
         "temperature 0, max_tokens 700, seed 7; JSON {value, chunk_id, quote}; Pydantic MethodCard, JobSpec and 6 tool schemas",
         "app/schema.py, app/tool_schemas.py", "values outside the whitelist or the bounds are refused (S10)"),
        ("local_model", "Local model", "Yes",
         "MLX on Apple Silicon, 4-bit base; Ollama qwen3:8b as the Auditor's local fallback",
         "scripts/mac_train.sh, config.yaml", f"{n['sec_per_paper']} s per paper on the Mac, no per-document cost"),
        ("rag_retrieval", "RAG retrieval", "Yes",
         "sections of at most 200 words (title kept), BM25, top-k 3; bge-m3 embeddings compared",
         "app/retrieval.py, docs/retrieval_ablation.md", f"recall@3 BM25 {n['recall3_bm25']} vs bge-m3 {n['recall3_dense']} (48 present fields)"),
        ("hybrid_reranking", "Hybrid search or reranking", "Yes (compared, not delivered)",
         "reciprocal rank fusion k 60; cross-encoder bge-reranker-v2-m3 on 8 candidates",
         "app/retrieval.py, config.yaml", f"fusion recall@3 {n['recall3_hybrid']}, below BM25 {n['recall3_bm25']}"),
        ("fine_tuning_distillation", "Fine-tuning or distillation", "Yes",
         f"LoRA rank {n['lora_rank']}, scale {n['lora_scale']}, {n['lora_layers']} layers, lr {n['lora_lr']}, {n['lora_iters']} iterations, "
         f"max-seq {n['max_seq']}, loss on the answer; {n['n_train']} train / {n['n_valid']} validation examples; teacher Claude",
         "scripts/make_sft.py, scripts/mac_train.sh, data/sft/", f"correct field {n['acc_base']} -> {n['acc_lora']}"),
        ("image_audio_video", "Image, audio or video", "Yes",
         "ReproChem Lens: browser speech recognition, 10 hand-checked concepts, narrated animated diagram",
         "app/lens/, docs/lens_router.md", f"router: right concept for {n['lens_router']} sentences, {n['lens_premises']} false premises caught"),
        ("evaluation", "Evaluation", "Yes",
         f"gold set {n['n_gold']} papers, 91 fields, checked by hand; baseline student-base; 95% bootstrap (2,000 resamples), paired differences",
         "eval/eval.py, docs/results.md", f"LoRA {n['acc_lora']} correct field; teacher-gold kappa {n['kappa_teacher_gold']}"),
        ("llm_as_judge", "LLM-as-a-judge", "No",
         "extraction: exact matching against a gold set made by people; Auditor (S9): every check is code (eval/checks.py), so there is no judge to compare with the code checks",
         "docs/DECISIONS.md section 6, agentic/auditor/eval/checks.py", f"teacher vs human gold: kappa {n['kappa_teacher_gold']}"),
        ("safety_testing", "Safety testing", "Yes",
         f"{n['attacks']} attacks on 6 entry points (OWASP LLM Top 10 2025); defences S1-S21",
         "scripts/security_eval.py, docs/security_results.md", f"attack success {n['asr']} {n['asr_ci']}; over-refusal: guards changed {n['over_refusal']} ordinary passages"),
        ("documentation_compliance", "Documentation and compliance", "Yes",
         "system card, CC licences of the 120 papers, pseudonymisation before any API call, internal documents never sent",
         "docs/system_card.md, docs/licences.md, app/anonymize.py", "allow_internal: false; papers not redistributed"),
    ]


def agentic_rows(n: dict) -> list[tuple]:
    """Agentic AI course rows."""
    return [
        ("agent_loop", "Agent loop and control strategy", "Yes",
         "ReAct in LangGraph, tool order enforced in code, up to 2 reflection rounds (citations, required tools); 8 model calls, 20k tokens, 240 s, checked before each call; reasoning effort low",
         "agentic/auditor/graph.py, policy.py", f"S5: 5 requests, {n['s5_tokens']} tokens each"),
        ("tools_function_calling", "Tools and function calling", "Yes",
         "4 agent tools (3 read, 1 write), 6 on the MCP server; tool_choice auto; Pydantic params and outputs",
         "app/tool_schemas.py, agentic/auditor/tools.py", f"trajectory checks passed {n['trajectory']} of runs"),
        ("mcp_server", "MCP server", "Yes",
         "FastMCP, stdio (agent) and Streamable HTTP (n8n); 6 tools, write tools only with --allow-write; no server reused",
         "server.py, agentic/auditor/mcp_tools.py", "called from the S3-style client, the agent and n8n"),
        ("memory", "Memory", "Yes",
         "short-term: one Run per request, checkpointer for the approval pause; long-term: lessons.md, procedural only; forget = delete the line",
         "agentic/auditor/memory.py, lessons.md", "nothing about a report is kept"),
        ("agentic_rag", "Agentic RAG", "Yes",
         "search as a tool, query rewritten by the agent, up to 4 searches, metal filter relaxed when empty",
         "agentic/auditor/corpus.py, tools.py", "citations checked against the passages returned"),
        ("framework", "Framework", "Yes", "LangGraph (StateGraph, ToolNode, interrupt), LangChain OpenAI client",
         "agentic/auditor/graph.py", "same graph for CLI, evaluation and Gradio"),
        ("multi_agent", "Multi-agent", "No", "one agent; the specialists are tools (student, rules, BM25)",
         "agentic/auditor/AGENT_SHEET.md", "decision justified on 5 questions"),
        ("human_approval", "Human approval", "Yes", "run_check: LangGraph interrupt; n8n: Wait node resumed by an approve link",
         "agentic/auditor/tools.py, agentic/auditor/n8n/", f"must-not-act cases passed {n['c_success']} runs"),
        ("n8n_workflow", "n8n workflow", "Yes", "webhook trigger, MCP Client node (Streamable HTTP), Wait + approval gate before run_check; no app action (S7 asks for one, not built)",
         "agentic/auditor/n8n/reprochem_audit_approval.json", n["n8n_result"]),
        ("coding_agent", "Coding agent", "Yes", "OpenCode with AGENTS.md and opencode.jsonc (read .env denied, push denied, tests allowed)",
         "AGENTS.md, opencode.jsonc, agentic/auditor/OPENCODE_TASK.md",
         f"MCP server over stdio declared for OpenCode, read tools only (checked with an MCP client); {n['opencode_result']}"),
        ("agent_evaluation", "Agent evaluation", "Yes",
         f"{n['cases']} cases in 3 categories (5 must-not-act), {n['runs']} runs (k = 3) at temperature 0, outcome and trajectory checks; tool recall, tool precision, forbidden calls",
         "agentic/auditor/eval/, agentic/results/eval_summary.json",
         f"success {n['success']}; pass^1 {n['pass1']}, pass^3 {n['pass3']} (commit {n['run_commit']}; A2, A4, C2 fixed after failing in this set); "
         f"tool recall {n['tool_recall']}, precision {n['tool_precision']}, {n['forbidden']} forbidden calls"),
        ("security_controls", "Security controls", "Yes",
         "policy in code, least privilege (read/write split, no keys in the server), budgets, lethal trifecta broken for private reports",
         "agentic/auditor/SAFETY_PLAN.md, policy.py", f"must-not-act {n['c_success']}; detector {n['det_precision']} precision, {n['det_recall']} recall"),
        ("production", "Production", "Yes",
         f"Gradio on 127.0.0.1; cost and latency per task; fallback qwen3:8b then gpt-oss-20b; local trace + Langfuse; no HTTP API (POST /ask not built)",
         "agentic/auditor/ui/, agentic/auditor/LAUNCH_CHECKLIST.md",
         f"latency p50 {n['lat_p50']} s, p95 {n['lat_p95']} s through OpenRouter (provider Groq); real cost "
         f"${n['real_cost_total']} for {n['runs']} runs (median ${n['cost_median']} per task at Groq list price, {n['price_date']}); "
         f"{n['fallback_result']}"),
    ]
