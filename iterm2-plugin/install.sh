#!/bin/bash
# Term-Relay iTerm2 Plugin Installer

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}=== Term-Relay iTerm2 Plugin Installer ===${NC}"
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ITERM2_SUPPORT_DIR="$HOME/Library/Application Support/iTerm2"

# Default to AutoLaunch
SCRIPTS_DIR="$ITERM2_SUPPORT_DIR/Scripts/AutoLaunch"
PLUGIN_DIR="$SCRIPTS_DIR/TermRelay"

# Remove old installation
[ -d "$PLUGIN_DIR" ] && rm -rf "$PLUGIN_DIR"

mkdir -p "$PLUGIN_DIR"

# Copy Python files
for file in "$SCRIPT_DIR"/*.py "$SCRIPT_DIR"/*.json; do
    [ -f "$file" ] && cp "$file" "$PLUGIN_DIR/" && echo "  Copied: $(basename "$file")"
done

# Create requirements marker
cat > "$PLUGIN_DIR/setup.cfg" << 'EOF'
[iterm2]
dependencies = aiohttp,cryptography
EOF

echo ""
echo -e "${GREEN}✓ Installed to: $PLUGIN_DIR${NC}"
echo ""
echo "Next:"
echo "  1. Restart iTerm2 (plugin will auto-start)"
echo "  2. Scripts → term_relay_toggle_share"
echo ""
echo -e "${YELLOW}Hotkey: Preferences → Keys → Key Bindings${NC}"
echo "  ⌘⇧R → Invoke Script Function → term_relay_toggle_share()"
