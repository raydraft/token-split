"""The status line runs as a standalone script, so it is tested as one."""

import colorsys
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import assistant

SCRIPT = Path(__file__).resolve().parent.parent / "statusline.py"
# macOS ships Python 3.9, which is what Claude Code will run the script with.
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
NO_DATA = "Token split: no data yet"


def run(stdin, script=SCRIPT):
    """Run the script and return its line without colours."""
    return re.sub(r"\x1b\[[\d;]*m", "", run_raw(stdin, script))


def run_raw(stdin, script=SCRIPT):
    text = stdin if isinstance(stdin, str) else json.dumps(stdin)
    done = subprocess.run([PYTHON, "-I", str(script)], input=text, capture_output=True, text=True, encoding="utf-8")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.count("\n") == 1
    return done.stdout.strip()


@pytest.fixture
def line(tmp_path):
    return lambda: run({"transcript_path": str(tmp_path / "current.jsonl")})


def test_shows_tokens_and_ratio_of_the_whole_project(write, line):
    write("current", assistant(1, "m1", out=57000), assistant(2, "m2", out=696))
    write("older/subagents/x", assistant(1, "m3", out=4))
    write("worker", assistant(1, "q1", model="qwen4", out=72263))
    assert line() == "Token split: Fable 5.2 57.7k (44%) · qwen4 72.3k (56%)"


def colours(write, tmp_path, *models):
    """Map each model name to the RGB colour its whole entry is printed in."""
    write("current", *(assistant(1, name, model=name, out=10) for name in models))
    raw = run_raw({"transcript_path": str(tmp_path / "current.jsonl")})
    assert raw.startswith("\x1b[0m\x1b[97mToken split: ") and raw.endswith("\x1b[0m")
    found = re.findall(r"\x1b\[38;2;(\d+);(\d+);(\d+)m(\S+) 10(?: \(\d+%\))?\x1b\[97m", raw)
    return {name: tuple(map(int, rgb)) for *rgb, name in found}


def luminance(rgb):
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def test_colours_are_stable_per_model(write, tmp_path):
    first = colours(write, tmp_path, "qwen4")
    assert first and first == colours(write, tmp_path, "qwen4")


@pytest.mark.parametrize(
    "names, min_gap",
    [
        (["llama", "qwen4"], 75),
        (["llama", "mistral", "qwen4"], 75),
        (["model-0", "model-1", "model-2"], 75),
        ([f"model-{i}" for i in range(9)], 35),
    ],
)
def test_colours_are_readable_and_distinct(write, tmp_path, names, min_gap):
    found = colours(write, tmp_path, *names)
    assert sorted(found) == names
    for rgb in found.values():
        assert (luminance(rgb) + 0.05) / (luminance((30, 30, 30)) + 0.05) >= 7
    hues = sorted(colorsys.rgb_to_hls(*(v / 255 for v in rgb))[0] * 360 for rgb in found.values())
    gaps = [b - a for a, b in zip(hues, hues[1:] + [hues[0] + 360])]
    assert min(gaps) >= min_gap


def test_more_models_than_hues_still_work(write, tmp_path):
    assert len(colours(write, tmp_path, *(f"model-{i}" for i in range(12)))) == 12


def test_single_model_needs_no_percentage(write, line):
    write("current", assistant(1, "m1", out=1234))
    assert line() == "Token split: Fable 5.2 1.2k"


def test_every_model_is_listed_claude_first_then_by_tokens(write, line):
    models = {"llama-4:70b": 600, "claude-haiku-5-5": 1, "qwen4": 900, "claude-opus-5-5": 500, "claude-x": 0}
    write("current", *(assistant(1, name, model=name, out=out) for name, out in models.items()))
    assert line() == "Token split: Opus 5.5 500 (25%) · Haiku 5.5 1 (<1%) · qwen4 900 (45%) · llama-4:70b 600 (30%)"


@pytest.mark.parametrize(
    "model, name",
    [
        ("claude-sonnet-5-5", "Sonnet 5.5"),
        ("claude-opus-4-20250514", "Opus 4"),
        ("claude-haiku-4-5-20251001", "Haiku 4.5"),
        ("claude-3-5-sonnet-20241022", "3-5-sonnet-20241022"),
        ("gpt-oss:20b", "gpt-oss:20b"),
        ("bad\x1b[31m\nname", "bad[31mname"),
    ],
)
def test_model_names(write, line, model, name):
    write("current", assistant(1, "m1", model=model, out=5))
    assert line() == f"Token split: {name} 5"


def test_repeated_message_ids_count_once_with_their_maximum(write, line):
    write("current", assistant(1, "m1", out=5), assistant(2, "m1", out=90), assistant(3, "m1", out=90))
    assert line() == "Token split: Fable 5.2 90"


@pytest.mark.parametrize(
    "tokens, text",
    [(999, "999"), (1000, "1.0k"), (999_949, "999.9k"), (999_950, "1.0M"), (2_340_000, "2.3M")],
)
def test_number_format(write, line, tokens, text):
    write("current", assistant(1, "m1", out=tokens))
    assert line() == f"Token split: Fable 5.2 {text}"


def test_damaged_transcripts_are_tolerated(write, line, tmp_path):
    broken = [
        "not json", "[]", '{"type": "assistant"}', '{"type": "assistant", "message": "x"}',
        '{"type": "assistant", "message": {"id": "a", "model": null, "usage": null}}',
        '{"type": "assistant", "message": {"id": "b", "model": "claude-x", "usage": {"output_tokens": null}}}',
    ]
    write("current", *broken, assistant(1, "m0", model="<synthetic>", out=7), assistant(2, "m1", out=10),
          '{"type": "assistant", "mess')
    (tmp_path / "binary.jsonl").write_bytes(b"\xff\xfe\x00")
    assert line() == "Token split: Fable 5.2 10"


@pytest.mark.parametrize(
    "stdin", ["", "broken", "[]", {}, {"transcript_path": None}, {"transcript_path": "/does/not/exist/x.jsonl"}]
)
def test_bad_input_never_fails(stdin):
    assert run(stdin) == NO_DATA


def test_works_as_a_standalone_copy(write, tmp_path):
    write("project/current", assistant(1, "m1", out=10))
    copy = shutil.copy(SCRIPT, tmp_path / "copy.py")
    assert run({"transcript_path": str(tmp_path / "project/current.jsonl")}, copy).endswith("Fable 5.2 10")


def test_worktrees_of_the_project_are_counted(write, tmp_path):
    """Claude Code names transcript folders after the path, so worktrees share the project's prefix."""
    write("-home-me-app/current", assistant(1, "m1", out=100))
    write("-home-me-app--claude-worktrees-a/w", assistant(1, "q1", model="qwen4", out=60))
    write("-home-me-app--claude-worktrees-b-2/sub/w", assistant(1, "q2", model="qwen4", out=40))
    assert run({"transcript_path": str(tmp_path / "-home-me-app/current.jsonl")}) == (
        "Token split: Fable 5.2 100 (50%) · qwen4 100 (50%)"
    )


def test_other_projects_are_not_counted(write, tmp_path):
    write("-home-me-app/current", assistant(1, "m1", out=100))
    for other in ("-home-me-app-2", "-home-me-app2--claude-worktrees-a", "-home-me", "x-home-me-app--claude-worktrees-a"):
        write(f"{other}/s", assistant(1, other, model="qwen4", out=7))
    assert run({"transcript_path": str(tmp_path / "-home-me-app/current.jsonl")}) == "Token split: Fable 5.2 100"
