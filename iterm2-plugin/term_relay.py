#!/usr/bin/env python3
"""
Term-Relay iTerm2 Plugin

Share terminals to term-relay Hub for remote control.
Press Cmd+Shift+R (configurable) to toggle sharing for the current terminal.
"""

import iterm2
import asyncio
import sys
import os

# Add plugin directory to path
plugin_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, plugin_dir)

from session_manager import session_manager
from config import HUB_URL


async def main(connection: iterm2.Connection):
    """Main entry point for iTerm2 plugin."""

    app = await iterm2.async_get_app(connection)

    # Register the toggle share RPC
    @iterm2.RPC
    async def term_relay_toggle_share():
        """Toggle terminal sharing for the current terminal."""
        try:
            # Get current terminal from the iTerm2 session API.
            window = app.current_terminal_window
            if not window:
                print("[TermRelay] No active window")
                return

            tab = window.current_tab
            if not tab:
                print("[TermRelay] No active tab")
                return

            session = tab.current_session
            if not session:
                print("[TermRelay] No active terminal")
                return

            # Toggle sharing
            is_shared = await session_manager.toggle_share(session)

            if is_shared:
                # Show notification that terminal is now shared
                # For production, we'd show a QR code popup here
                print(f"[TermRelay] Terminal {session.session_id} is now shared")

                # Get binding URL for display
                url = await session_manager.get_binding_url()
                if url:
                    print(f"[TermRelay] Share URL: {url}")
                    # TODO: Display QR code in popup
            else:
                print(f"[TermRelay] Terminal sharing stopped")

        except Exception as e:
            print(f"[TermRelay] Error: {e}")
            import traceback
            traceback.print_exc()

    await term_relay_toggle_share.async_register(connection)
    print(f"[TermRelay] Plugin loaded. Hub: {HUB_URL}")
    print("[TermRelay] Use Scripts > term_relay_toggle_share to toggle sharing")

    # Register keyboard shortcut
    # Note: iTerm2 doesn't directly support hotkey registration via Python API
    # Users need to configure the hotkey manually in:
    # Preferences > Keys > Key Bindings > Add:
    #   Keyboard Shortcut: Cmd+Shift+R
    #   Action: Invoke Script Function
    #   Function: term_relay_toggle_share()

    # Keep the plugin running
    while True:
        await asyncio.sleep(1)


# Entry point for iTerm2
iterm2.run_forever(main)
