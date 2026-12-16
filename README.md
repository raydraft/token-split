# token-split

A status line for [Claude Code](https://claude.com/claude-code) that shows which model did the work:
output tokens per model in the current project, including subagents and local LLM workers.

    Token split: Fable 5.2 102.9k (55%) · qwen4 83.4k (45%) · Sonnet 5.5 561 (<1%)

Models are sorted by tokens, largest first.

One Python file, no dependencies. It only reads local files, writes nothing and needs no network.

## Install

Requires Python 3.9 or newer. On macOS, `/usr/bin/python3` comes with the Command Line Tools (`xcode-select --install`).
Windows is untested.

1. Download the script:

       curl -fsSL -o ~/.claude/token-split.py https://raw.githubusercontent.com/raydraft/token-split/main/statusline.py

2. Add this to `~/.claude/settings.json`:

       "statusLine": {"type": "command", "command": "/usr/bin/python3 -I ~/.claude/token-split.py"}

To turn it off, remove the `statusLine` entry.

## What is counted

- Claude Code passes the path of the current session transcript to the script. All `.jsonl` transcripts in that
  folder are read, so the numbers cover every session of the project.
- Sessions in worktrees under `.claude/worktrees/` of the project count too, even after the worktree is removed.
  Worktrees elsewhere count as separate projects.
- One response can span several lines that repeat the same token count. Each message counts once, with its highest value.
- Model names come from the transcripts. Claude models are shortened (`claude-fable-5-2` becomes `Fable 5.2`),
  all others appear as their server reports them.
- Other models are counted if they run through Claude Code, for example with `ANTHROPIC_BASE_URL` pointing to a local
  server. Tools with their own logs, such as Codex, are not.
- Only output tokens are counted. Models split text into tokens differently, so the comparison is approximate.
- Reading stops after one second; the line then ends with `(incomplete)`.

## Colours

Each model gets a colour computed from its name, adjusted to equal brightness for dark themes. It stays the same
unless two models in one project would look too similar; then one of them moves to another hue.

## Tests

    python3 -m venv .venv && .venv/bin/pip install pytest
    .venv/bin/python -m pytest -q

## Credits

Idea, direction and complaints about the colours: raydraft. Code: Claude and Qwen, who are also the reason this tool exists.

## License

[0BSD](LICENSE): do whatever you want, no attribution needed.
