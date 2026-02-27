# Open Manager

A terminal UI (TUI) application for managing multiple AI coding agents from a single inbox-style view.

## Features

- **Inbox-style interface**: Agents that need input automatically surface as interactive cards
- **Multi-agent support**: Manage Claude Code, OpenCode, Aider, Codex, Gemini CLI, and custom agents
- **PTY management**: Each agent runs in its own pseudo-terminal with full output capture
- **Smart status detection**: Automatically detects when agents are waiting for input
- **Keyboard-driven**: Efficient navigation with numbered cards and quick-select keys

## Installation

```bash
pip install -e .
```

## Usage

Run the application:

```bash
open-manager
```

Or directly:

```bash
python -m open_manager.main
```

## Keybindings

### Home View

| Key | Action |
|-----|--------|
| `n` | Open agent picker |
| `j`/`k` | Navigate between waiting cards |
| `Tab` | Cycle through waiting cards |
| `1`-`9` | Quick-select card by number, enter input |
| `Enter`/`i` | Start typing response to focused card |
| `v` | View full output of focused agent |
| `c` | Send Ctrl-C to focused agent |
| `x` | Kill focused agent |
| `q` | Quit (kills all agents) |

### Input Mode

| Key | Action |
|-----|--------|
| `Enter` | Send response, return to home |
| `Esc` | Cancel input, return to home |

### Browse Mode

| Key | Action |
|-----|--------|
| `↑`/`↓` | Scroll output |
| `Esc`/`q` | Back to home |

## Testing

A test agent script is included for testing without real AI agents:

```bash
python test_agent.py
```

This simulates an agent that asks questions periodically.

## Architecture

```
open_manager/
├── __init__.py     # Package info
├── main.py         # Entry point
├── agent.py        # PTY session management, ring buffer, status detection
├── manager.py      # Session lifecycle (launch, kill, list)
└── app.py          # Textual TUI (home view, cards, picker, browse)
```

## Dependencies

- **textual** - TUI framework
- **ptyprocess** - PTY management
