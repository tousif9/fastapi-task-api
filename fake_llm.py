"""A fake model for tests: replies from a script, records every call, never touches the network."""

from types import SimpleNamespace


def reply(content: str, prompt_tokens: int = 620, completion_tokens: int = 45, model: str = "fake/model"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
        model=model,
    )


GOOD = '{"title": "Buy milk", "category": "errand", "priority": "normal", "confidence": 0.9, "reason": "Shopping."}'


class FakeClient:
    def __init__(self, script):
        self.script = list(script)  # each item is a reply object or an exception to raise
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
