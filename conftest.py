"""Helpers to write small fake transcripts."""

import json

import pytest


def assistant(second, msg_id, model="claude-fable-5-2", out=10):
    return {
        "type": "assistant",
        "timestamp": f"2026-01-01T10:00:{second:02d}.000Z",
        "message": {"id": msg_id, "model": model, "usage": {"input_tokens": 1, "output_tokens": out}, "content": []},
    }


@pytest.fixture
def write(tmp_path):
    """write(name, *lines) stores a transcript; str lines are written verbatim."""

    def _write(name, *lines):
        path = tmp_path / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines),
            encoding="utf-8",
        )
        return path

    return _write
