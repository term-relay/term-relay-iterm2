"""
Terminal manager for term-relay iTerm2 plugin.
Implements a bury-and-proxy pattern for seamless terminal sharing.
"""

import asyncio
from typing import Optional, Dict, Set
import iterm2

from hub_client import HubClient
from device import DeviceIdentity
from config import HUB_URL, CONFIG_DIR


class SharedSession:
    """Represents a shared iTerm2 terminal."""

    def __init__(self, session: iterm2.Session, hub: HubClient):
        self.session = session
        self.session_id = session.session_id
        self.hub = hub
        self._stream_task: Optional[asyncio.Task] = None
        self._receive_task: Optional[asyncio.Task] = None
        self._original_grid: Optional[iterm2.util.Size] = None
        self._is_buried = False

    async def start(self):
        """Start sharing this session."""
        # Remember original grid size
        profile = await self.session.async_get_profile()
        # Note: We can't easily get current grid size, so we'll work with the live session

        # Bury the session
        await self.session.async_set_buried(True)
        self._is_buried = True
        print(f"[SharedSession] Terminal {self.session_id} buried")

        # Connect to Hub
        if not await self.hub.connect():
            await self.stop()
            raise Exception("Failed to connect to Hub")

        # Set up input/resize handlers
        self.hub.on_input(self._handle_input)
        self.hub.on_resize(self._handle_resize)

        # Start streaming output
        self._stream_task = asyncio.create_task(self._stream_output())

        # Start receiving from Hub
        self._receive_task = asyncio.create_task(self.hub.run_receive_loop())

        print(f"[SharedSession] Terminal {self.session_id} is now shared")

    async def stop(self):
        """Stop sharing this terminal."""
        # Cancel tasks
        if self._stream_task:
            self._stream_task.cancel()
            try:
                await self._stream_task
            except asyncio.CancelledError:
                pass

        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass

        # Close Hub connection
        await self.hub.close()

        # Restore session (disinter)
        if self._is_buried:
            await self.session.async_set_buried(False)
            self._is_buried = False
            print(f"[SharedSession] Terminal {self.session_id} restored")

        print(f"[SharedSession] Terminal {self.session_id} sharing stopped")

    async def _stream_output(self):
        """Stream terminal output to Hub."""
        try:
            async with self.session.get_screen_streamer(want_contents=True) as streamer:
                while True:
                    screen = await streamer.async_get()
                    if screen is None:
                        continue

                    # Convert screen contents to sendable format
                    lines = []
                    for line_num in range(screen.number_of_lines):
                        line = screen.line(line_num)
                        lines.append(line.string)

                    await self.hub.send_screen_content(
                        lines=lines,
                        cursor_x=screen.cursor_x,
                        cursor_y=screen.cursor_y,
                        cols=screen.number_of_columns,
                        rows=screen.number_of_lines
                    )

        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"[SharedSession] Stream error: {e}")

    async def _handle_input(self, data: bytes):
        """Handle input from remote client."""
        try:
            text = data.decode("utf-8", errors="replace")
            await self.session.async_send_text(text)
        except Exception as e:
            print(f"[SharedSession] Input error: {e}")

    async def _handle_resize(self, rows: int, cols: int):
        """Handle resize from remote client."""
        try:
            # Resize the buried session
            # Note: This requires setting grid size through profile or other means
            # iTerm2 API may not directly support resize of buried sessions
            # For now, we'll try using async_set_grid_size if available
            new_size = iterm2.util.Size(cols, rows)
            # This may not work for buried sessions - needs verification
            print(f"[SharedSession] Resize request: {cols}x{rows}")
        except Exception as e:
            print(f"[SharedSession] Resize error: {e}")


class SessionManager:
    """Manages all shared terminals."""

    def __init__(self):
        self._shared_sessions: Dict[str, SharedSession] = {}
        self._device: Optional[DeviceIdentity] = None

    def _get_device(self) -> DeviceIdentity:
        """Get or create device identity."""
        if self._device is None:
            self._device = DeviceIdentity(CONFIG_DIR, HUB_URL)
            self._device.load_or_create()
        return self._device

    def is_shared(self, session_id: str) -> bool:
        """Check if a session is currently shared."""
        return session_id in self._shared_sessions

    async def toggle_share(self, session: iterm2.Session) -> bool:
        """Toggle sharing for a session. Returns True if now shared, False if stopped."""
        session_id = session.session_id

        if self.is_shared(session_id):
            # Stop sharing
            await self.stop_share(session_id)
            return False
        else:
            # Start sharing
            await self.start_share(session)
            return True

    async def start_share(self, session: iterm2.Session):
        """Start sharing a terminal."""
        session_id = session.session_id

        if self.is_shared(session_id):
            print(f"[SessionManager] Terminal {session_id} is already shared")
            return

        device = self._get_device()
        hub = HubClient(HUB_URL, device)

        shared = SharedSession(session, hub)
        self._shared_sessions[session_id] = shared

        try:
            await shared.start()
        except Exception as e:
            del self._shared_sessions[session_id]
            raise e

    async def stop_share(self, session_id: str):
        """Stop sharing a terminal."""
        if not self.is_shared(session_id):
            print(f"[SessionManager] Terminal {session_id} is not shared")
            return

        shared = self._shared_sessions[session_id]
        await shared.stop()
        del self._shared_sessions[session_id]

    async def stop_all(self):
        """Stop all shared terminals."""
        for session_id in list(self._shared_sessions.keys()):
            await self.stop_share(session_id)

    async def get_binding_url(self) -> Optional[str]:
        """Get a binding URL for device pairing."""
        device = self._get_device()
        hub = HubClient(HUB_URL, device)

        result = await hub.create_binding_code()
        if result:
            return result.get("url")
        return None


# Global session manager instance
session_manager = SessionManager()
