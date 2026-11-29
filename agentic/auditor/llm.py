"""The agent model and its fallbacks (config.yaml auditor.model and auditor.fallbacks).

Primary: Groq openai/gpt-oss-120b. Fallbacks, in order: local Ollama qwen3:8b,
then Groq openai/gpt-oss-20b. LangChain's with_fallbacks() moves to the next
model when a call raises (connection error, rate limit, server error).
"""
from __future__ import annotations

import os

from langchain_openai import ChatOpenAI


def chat_model(c: dict) -> ChatOpenAI:
    """One OpenAI-compatible chat model from a config entry."""
    key = c.get("api_key_env", "none")
    kwargs = {}
    extra = dict(c.get("extra_body") or {})
    if c.get("reasoning_effort") and "gpt-oss" in c["name"]:
        if "openrouter.ai" in c["base_url"]:
            extra["reasoning"] = {"effort": c["reasoning_effort"]}     # OpenRouter's name for it
        else:
            kwargs["reasoning_effort"] = c["reasoning_effort"]
    if extra:
        kwargs["extra_body"] = extra
    return ChatOpenAI(base_url=c["base_url"], model=c["name"],
                      api_key=os.environ.get(key, "missing") if key != "none" else "ollama",
                      temperature=c.get("temperature", 0), max_tokens=c.get("max_tokens", 3000),
                      # Free-tier rate limits answer 429: the client waits and retries before giving up.
                      max_retries=c.get("max_retries", 6), timeout=c.get("timeout", 120), **kwargs)


def with_tools(models: list[dict], tools: list):
    """The first model bound to the tools, falling back to the next ones in order."""
    if not models:
        raise RuntimeError("no agent model allowed for this request")
    bound = [chat_model(c).bind_tools(tools) for c in models]
    return bound[0].with_fallbacks(bound[1:]) if len(bound) > 1 else bound[0]
