# Term-Relay iTerm2 Plugin

Share your iTerm2 terminal sessions to term-relay Hub for remote control.

## Installation

### 1. Enable iTerm2 Python API

1. Open iTerm2
2. Go to **Preferences** → **General** → **Magic**
3. Check **Enable Python API**
4. If prompted, allow iTerm2 to download the Python runtime

### 2. Install Plugin Dependencies

```bash
# Install required Python packages in iTerm2's Python environment
~/Library/ApplicationSupport/iTerm2/iterm2env/versions/*/bin/pip install \
    aiohttp \
    cryptography
```

### 3. Copy Plugin to Scripts Directory

```bash
# Create Scripts directory if it doesn't exist
mkdir -p ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch

# Copy plugin files
cp -r iterm2-plugin/* ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/TermRelay/
```

### 4. Configure Hotkey (Optional)

To add a keyboard shortcut for toggling share:

1. Go to **Preferences** → **Keys** → **Key Bindings**
2. Click **+** to add a new binding
3. Set:
   - **Keyboard Shortcut**: `⌘⇧R` (Cmd+Shift+R)
   - **Action**: Invoke Script Function
   - **Function**: `term_relay_toggle_share()`

## Usage

### Using the Menu

1. Go to **Scripts** menu in iTerm2
2. Click **term_relay_toggle_share**

### Using Hotkey

If you configured the hotkey, press `Cmd+Shift+R` in any terminal session.

### What Happens

1. The current session is **buried** (hidden but still running)
2. The session connects to term-relay Hub
3. A share URL is generated (check iTerm2 logs for now)
4. Remote clients can control the session via the Hub

To stop sharing, use the same menu item or hotkey again.

## Configuration

Edit `config.py` to change:

- `HUB_URL`: Your term-relay Hub server URL
- `CONFIG_DIR`: Directory for device identity storage

## Troubleshooting

### Check Logs

```bash
# View iTerm2 script logs
tail -f ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/TermRelay/*.log
```

### Restart Plugin

1. Go to **Scripts** → **Manage** → **Console**
2. Find the TermRelay script and restart it

### Common Issues

- **"No active session"**: Make sure a terminal tab is focused
- **"Failed to connect to Hub"**: Check Hub URL and network connectivity
- **Session not appearing**: The session is buried - use the share toggle again to restore it
