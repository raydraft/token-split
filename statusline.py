#!/usr/bin/env python3
"""Status line for Claude Code: output tokens per model in the current project."""
import colorsys
import hashlib
import json
import re
import sys
import time
from pathlib import Path

NO_DATA = "Token split: no data yet"

# Claude Code dims the status line: reset first, then set our own colours.
RESET, WHITE = "\033[0m", "\033[97m"
LUMINANCE = 0.4  # same brightness for every hue, about 7:1 contrast on dark backgrounds
HUES = 9  # evenly spaced, so up to 9 models are clearly distinct


def fmt_number(n: int) -> str:
    """Format a token count: 999, 1.0k, 2.3M."""
    if n < 1000:
        return str(n)
    if n < 999_950:
        return f"{n / 1000:.1f}k"
    return f"{n / 1_000_000:.1f}M"


def is_claude(model: str) -> bool:
    return model.startswith("claude-")


def display_name(model: str) -> str:
    """Shorten claude-fable-5-2 to 'Fable 5.2'; keep other names, minus control characters."""
    match = re.fullmatch(r"claude-([a-z]+)-(\d{1,2})(?:-(\d{1,2}))?(?:-\d{8})?", model)
    if match:
        family, major, minor = match.groups()
        return f"{family.capitalize()} {major}" + (f".{minor}" if minor else "")
    name = model[len("claude-"):] if is_claude(model) else model
    return "".join(char for char in name if char.isprintable())


def _parse_assistant(line: str):
    """Parse one line into (message id, model, output tokens), or None if unusable."""
    try:
        entry = json.loads(line)
    except ValueError:
        return None
    message = entry.get("message") if isinstance(entry, dict) else None
    if not isinstance(message, dict):
        return None
    usage = message.get("usage")
    key, model = message.get("id"), message.get("model")
    out = usage.get("output_tokens") if isinstance(usage, dict) else None
    if not isinstance(key, str) or not isinstance(model, str) or not isinstance(out, int):
        return None
    return None if model == "<synthetic>" else (key, model, out)


def transcript_dirs(project: Path) -> list:
    """The project's transcript folder plus those of its worktrees in .claude/worktrees/."""
    return [project, *sorted(project.parent.glob(f"{project.name}--claude-worktrees-*"))]


def scan(directories: list, deadline: float) -> tuple:
    """Map message id to (model, max output tokens); return (messages, complete)."""
    messages: dict = {}
    for path in (path for directory in directories for path in sorted(directory.rglob("*.jsonl"))):
        try:
            with path.open(encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if time.monotonic() > deadline:
                        return messages, False
                    parsed = _parse_assistant(line) if '"assistant"' in line else None
                    if parsed:
                        key, model, out = parsed
                        messages[key] = (model, max(out, messages.get(key, (model, 0))[1]))
        except OSError:
            continue
    return messages, True


def pick_hues(models: list) -> dict:
    """Derive a hue in degrees from each model name; a taken one moves on to a free one."""
    slots: dict = {}
    gap = 2 if len(models) <= HUES // 3 else 1  # few models: keep neighbouring hues free too
    for model in sorted(models):
        slot = int(hashlib.md5(model.encode("utf-8", "replace")).hexdigest(), 16) % HUES
        while len(slots) < HUES and any(
            min((slot - taken) % HUES, (taken - slot) % HUES) < gap for taken in slots.values()
        ):
            slot = (slot + 4) % HUES  # 4 and 9 share no factor, so every slot is tried
        slots[model] = slot
    return {model: slot * 360 // HUES for model, slot in slots.items()}


def colour(hue: int) -> str:
    """Escape code for a hue, with its lightness adjusted to the common luminance."""
    low, high = 0.0, 1.0
    for _ in range(12):
        lightness = (low + high) / 2
        rgb = colorsys.hls_to_rgb(hue / 360, lightness, 0.85)
        red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
        if 0.2126 * red + 0.7152 * green + 0.0722 * blue < LUMINANCE:
            low = lightness
        else:
            high = lightness
    return "\033[38;2;{};{};{}m".format(*(round(c * 255) for c in rgb))


def format_entry(model: str, out: int, total: int) -> str:
    """Name, tokens and, if other models were used too, the share."""
    entry = f"{display_name(model)} {fmt_number(out)}"
    if out == total:
        return entry
    share = out / total * 100
    return f"{entry} (<1%)" if share < 1 else f"{entry} ({share:.0f}%)"


def build_line() -> str:
    """Read the stdin JSON and build the status line."""
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        return NO_DATA
    transcript = data.get("transcript_path") if isinstance(data, dict) else None
    if not isinstance(transcript, str) or not Path(transcript).parent.is_dir():
        return NO_DATA
    messages, complete = scan(transcript_dirs(Path(transcript).parent), time.monotonic() + 1.0)
    totals: dict = {}
    for model, out in messages.values():
        totals[model] = totals.get(model, 0) + out
    used = [(model, out) for model, out in totals.items() if out]
    if not used:
        return NO_DATA
    # Claude models first, then all others, each group by tokens.
    used.sort(key=lambda item: (not is_claude(item[0]), -item[1]))
    total = sum(out for _, out in used)
    hues = pick_hues([model for model, _ in used])
    line = "Token split: " + " · ".join(
        f"{colour(hues[model])}{format_entry(model, out, total)}{WHITE}" for model, out in used
    )
    return line if complete else f"{line} (incomplete)"


def main() -> None:
    """Print exactly one line; never fail."""
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        line = build_line()
    except Exception:
        line = NO_DATA
    print(f"{RESET}{WHITE}{line}{RESET}")


if __name__ == "__main__":
    main()
