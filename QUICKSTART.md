# term-relay-iterm2 Quick Start

## Prerequisites

- macOS + iTerm2
- iTerm2 Python API enabled:
  1) iTerm2 -> Settings -> General -> Magic -> Enable Python API
  2) Install iTerm2 Python runtime when prompted
- Hub running (for example from `../term-relay-platform`)
- Extension launcher available:
  - preferred: `term-relay-ext` in `PATH`
  - or sibling checkout at `../term-relay-cli`
  - or set `TERM_RELAY_EXT_LAUNCHER=/absolute/path/to/term-relay-ext`

## 1) Start iTerm2 Bridge

```bash
./dev/iterm2-bridge.sh --socket /tmp/term-relay-iterm2.sock
```

If `it2run` is not in PATH, set:

```bash
IT2RUN_BIN=/Applications/iTerm.app/Contents/Resources/it2run ./dev/iterm2-bridge.sh
```

## 2) List iTerm2 Panes

```bash
./dev/iterm2-relay.sh list
```

Optional filters:

```bash
./dev/iterm2-relay.sh list --tab codex
./dev/iterm2-relay.sh list --tab 3
./dev/iterm2-relay.sh list --json
```

## 3) Share One Existing Pane

```bash
./dev/iterm2-relay.sh share <pane-id>
```

Equivalent URI form:

```bash
./dev/iterm2-relay.sh share iterm2://pane/<pane-id>
```

The helper exports `TERM_RELAY_ITERM2_BRIDGE_SOCKET` and invokes the extension
launcher with `TERM_RELAY_AUTO_TMUX=0`.

Default Hub is `https://termrelay.app:8443/`. When testing against a local Hub,
pass `--hub http://localhost:17283` explicitly.

## 4) Stop

- `Ctrl+C` in `iterm2-relay` sharing terminal stops relay only.
- `Ctrl+C` in bridge terminal stops the local bridge service.

## Troubleshooting

Socket not found:
- Start bridge first: `./dev/iterm2-bridge.sh --socket /tmp/term-relay-iterm2.sock`
- Or pass the matching socket: `--socket /path/to/socket`

Launcher not found:
- Ensure `term-relay-ext` is in PATH
- Or set `TERM_RELAY_EXT_LAUNCHER=/absolute/path/to/term-relay-ext`
- Or keep sibling checkout at `../term-relay-cli`
