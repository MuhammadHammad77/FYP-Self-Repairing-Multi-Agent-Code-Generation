"""Shared base – test helpers – owner: Muhammad Hammad

ScriptedProvider plays the LLM: a test gives the answer for every call key, so all situations
(disagreement, invalid JSON, provider down) can be tested without internet.
"""
import json

from app.services.llm_client import LLMClient, hashed_embedding


def reqs(*texts, category="rule"):
    return json.dumps({"requirements": [{"text": t, "category": category} for t in texts]})


def again(**texts):
    """Re-extraction answer: again(R1="new text", R2=None) – None means not needed."""
    items = [
        {"code": c, "needed": t is not None, "text": t or "old text", "category": "rule"} for c, t in texts.items()
    ]
    return json.dumps({"requirements": items})


class ScriptedProvider:
    """answers: key -> text, or a list of texts (one per call; the last one is repeated), or an Exception."""

    name = "scripted"

    def __init__(self, answers):
        self.answers = {k: list(v) if isinstance(v, list) else [v] for k, v in answers.items()}
        self.calls = []  # (key, temperature, prompt)

    def complete(self, prompt, *, key, temperature):
        self.calls.append((key, temperature, prompt))
        queue = self.answers.get(key) or self.answers[key.rsplit(".", 1)[0]]
        value = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(value, BaseException):
            raise value
        return value, 10

    def embed(self, texts):
        return [hashed_embedding(t) for t in texts]

    def client(self):
        return LLMClient(provider=self, sleep=lambda _: None)

    def keys(self):
        return [c[0] for c in self.calls]
