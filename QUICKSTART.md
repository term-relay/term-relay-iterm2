# Term-Relay Quick Start

## Phase 2 Cloud Mode

### Step 1: Start Hub Server (local dev)

```bash
./dev/hub.sh
```

You should see logs like:
```
Hub server starting on port 17283
Starting server on :17283
```

### Step 2: Start CLI (in another terminal)

**Bind device (recommended first run)**:
```bash
./dev/term-relay.sh --bind
```

This prints a binding code and a terminal QR. Scanning is optional; you can
also type the code into the web UI.

**Start a session**:
```bash
./dev/term-relay.sh bash
```

On first run, the CLI generates a device identity (Ed25519 keys) and registers
with the Hub automatically, then authenticates to retrieve a device token.

### Step 3: Access from Browser (local dev)

Open: http://localhost:17283

> Note: the CLI now defaults to the hosted Hub at `https://relay.appyun.io:8443/`.
> Use the dev scripts (or `--hub http://localhost:17283`) when running locally.

If you did not scan the QR code, click **Bind** and enter the binding code.
After binding, select the device and open a session.

### Optional: Local Push Notifications (localhost)

Push works on `http://localhost` without extra certificates.

1) Select a specific device (not "All devices")
2) Click **Enable Push** and allow notifications
3) Click **Test Push**

Hub stores VAPID keys at `<data-dir>/vapid.json` and subscriptions in
`<data-dir>/push.db`.

---

## Phase 1 Local Mode (Deprecated)

Phase 1 local WebSocket server has been removed. All functionality now uses the Hub server.

---

## Troubleshooting

**Error: "connection refused"**
- Make sure Hub server is running first:
  `./dev/hub.sh`
- Check port 17283 is not in use: `lsof -i :17283`

**Error: "Authentication failed"**
- Verify the Hub is reachable and the device identity was created successfully
- Run `./term-relay --bind` again to regenerate a binding code

---

## Architecture

```
CLI (PTY) ←→ Hub Server (17283) ←→ Web Clients
```

---

## Hotkeys (CLI)

When running inside a real terminal:

- `Ctrl+Alt+H`: reclaim size control
- `Ctrl+Alt+T`: toggle "auto reclaim on typing"
- `Ctrl+Alt+M`: show hotkey menu
- `Ctrl+Alt+Q`: stop local relay client (detach relay; does not kill shared session)
  - fallback: `Alt+Q` or `Ctrl+Q` on terminals that do not preserve `Ctrl+Alt` combos

These control layout authority (PTY size). Input remains shared.

---

## Testing (before commit)

```bash
go test ./...
cd hub && go test ./...
node --test hub/web/*.test.js
```

---

## Extension MVP (new launcher)

Minimal extension-based launcher:

```bash
./dev/term-relay-ext.sh --hub http://localhost:17283 bash
```

Default behavior matches `dev/term-relay.sh`: when started from an interactive
non-tmux terminal and tmux is available, it bootstraps into tmux automatically.
Set `TERM_RELAY_AUTO_TMUX=0` to disable this.

Default uses the existing RPC extension protocol (`adapter.type=rpc-v1`):
- launcher: `cmd/term-relay-ext/main.go`
- extension: `cmd/term-relay-ext-spawn/main.go`
- manifest: `extensions/spawn/term-relay.extension.json`

Simpler protocol option (`adapter.type=simple-io-v1`) is also available. This
mode is intended for extension authors who only want to translate terminal
input/output/resize/exit events:

```bash
./dev/term-relay-ext.sh --hub http://localhost:17283 \
  -ext-manifest extensions/simpleio-spawn/term-relay.extension.json bash
```

Reference implementation:
- extension: `cmd/term-relay-ext-simpleio-spawn/main.go`
- manifest: `extensions/simpleio-spawn/term-relay.extension.json`

Python implementation of the same spawn pattern (`simple-io-v1`):

```bash
./dev/term-relay-ext.sh --hub http://localhost:17283 \
  -ext-manifest extensions/python-spawn/term-relay.extension.json \
  bash
```

Both Python examples share a tiny SDK (`extensions/python_sdk/sdk.py`) that
handles JSONL protocol parsing/writing:
- `SimpleIOServer`: `simple-io-v1` event loop
- `JsonRPCServer`: `rpc-v1` request/response + notifications

Tmux attach is also available via extension manifest (without changing
`dev/term-relay-tmux.sh`):

```bash
./dev/term-relay-ext.sh --hub http://localhost:17283 \
  -ext-manifest extensions/tmux/term-relay.extension.json share %0
```

Optional:
- add `--allow-nested` after `share` to bypass relay-managed pane guard.
- this runs as attach relay (headless): no local tmux pane interaction mirror;
  stop with `Ctrl+C`.
- default `auto tmux bootstrap` is disabled for the tmux manifest path (unless
  you explicitly set `TERM_RELAY_AUTO_TMUX=1`).

Python tmux extension example (`rpc-v1`, runs extension process):

```bash
TERM_RELAY_AUTO_TMUX=0 ./dev/term-relay-ext.sh --hub http://localhost:17283 \
  -ext-manifest extensions/python-tmux/term-relay.extension.json \
  share %0
```

Python iTerm2 attach skeleton (`rpc-v1`, expects a local iTerm2 bridge socket):

```bash
# start bridge first (runs via iTerm2 Python runtime)
./dev/iterm2-bridge.sh --socket /tmp/term-relay-iterm2.sock

TERM_RELAY_AUTO_TMUX=0 \
TERM_RELAY_ITERM2_BRIDGE_SOCKET=/tmp/term-relay-iterm2.sock \
./dev/term-relay-ext.sh --hub http://localhost:17283 \
  -ext-manifest extensions/python-iterm2/term-relay.extension.json \
  iterm2://pane/<pane-id>
```

Or use the helper wrapper:

```bash
# list pane ids (requires bridge list_targets support)
./dev/iterm2-relay.sh list

# filter by tab index/id/title substring
./dev/iterm2-relay.sh list --tab codex

# share one pane
./dev/iterm2-relay.sh share <pane-id> -hub http://localhost:17283
```

The local bridge service should speak JSONL frames:
- extension -> bridge: `attach/input/resize/detach/list_targets`
- bridge -> extension: `attached/output/exit/error/targets`
