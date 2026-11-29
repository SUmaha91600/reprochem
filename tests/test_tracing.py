import os
import sys
import unittest
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.retrieval import Dense
from app.tracing import observe, trace_entry, trace_request


class RecordingClient:
    def __init__(self):
        self.observations = []

    @contextmanager
    def start_as_current_observation(self, **details):
        updates = Mock()
        self.observations.append((details, updates))
        yield SimpleNamespace(trace_id="test-trace-id", update=updates)


class TracingTest(unittest.TestCase):
    def test_open_entry_reuses_agent_root_and_keeps_only_safe_summaries(self):
        client = RecordingClient()
        sdk = SimpleNamespace(propagate_attributes=Mock(return_value=nullcontext()))
        with patch.dict(sys.modules, {"langfuse": sdk}):
            with patch.dict(os.environ, {"REPROCHEM_LANGFUSE": "1"}):
                with trace_request(2, client) as trace:
                    with trace_entry("reprochem.mcp.extract", "tool", "mcp", {"retrieval_mode": "bm25"}) as child:
                        self.assertIsNone(child)
                        with observe("reprochem.retrieve.passages", "retriever", input_summary={"field": "basis"}) as event:
                            event.output = {"passage_count": 2}
                    trace.output = {"outcome": "finished"}

        (root, root_update), (retriever, retriever_update) = client.observations
        self.assertEqual(root, {"name": "reprochem.agent.run", "as_type": "agent", "input": {"scenario": 2}})
        root_update.assert_called_once_with(output={"outcome": "finished"})
        self.assertEqual(retriever["as_type"], "retriever")
        retriever_update.assert_called_once_with(output={"passage_count": 2})
        sdk.propagate_attributes.assert_called_once_with(tags=["agent"], trace_name="reprochem.agent.run")

    def test_export_reports_error_class_without_message(self):
        client = RecordingClient()
        sdk = SimpleNamespace(propagate_attributes=lambda **_: nullcontext())
        with patch.dict(sys.modules, {"langfuse": sdk}):
            with self.assertRaisesRegex(ValueError, "private content"):
                with trace_request(2, client):
                    with observe("reprochem.agent.decide", "generation", "test-model"):
                        raise ValueError("private content")

        for _, update in client.observations:
            update.assert_any_call(level="ERROR", status_message="ValueError")
            self.assertNotIn("private content", repr(update.call_args_list))

    def test_embedding_exports_model_and_provider_usage_without_documents(self):
        client = RecordingClient()
        sdk = SimpleNamespace(propagate_attributes=lambda **_: nullcontext())
        embedder = Dense([], {"embedder": "test-embedding-model"})
        embedder._client = SimpleNamespace(embeddings=SimpleNamespace(create=Mock(return_value=SimpleNamespace(
            data=[SimpleNamespace(embedding=[1, 0])], usage=SimpleNamespace(prompt_tokens=4),
        ))))
        with patch.dict(sys.modules, {"langfuse": sdk}), trace_request(2, client):
            self.assertEqual(embedder.encode(["private passage"]), [[1, 0]])

        details, update = client.observations[1]
        self.assertEqual(details["as_type"], "embedding")
        self.assertEqual(details["model"], "test-embedding-model")
        self.assertEqual(details["input"], {"batch_size": 1})
        update.assert_any_call(usage_details={"input": 4})


if __name__ == "__main__":
    unittest.main()
