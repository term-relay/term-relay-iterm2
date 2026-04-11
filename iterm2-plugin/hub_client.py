"""
Hub WebSocket client for term-relay.
Implements the Hub protocol for terminal relay.
"""

import asyncio
import json
import time
import ssl
from typing import Optional, Callable, Awaitable, Dict, Any
from urllib.parse import urlparse
import aiohttp

from device import DeviceIdentity


class HubClient:
    """WebSocket client for term-relay Hub."""

    def __init__(self, hub_url: str, device: DeviceIdentity):
        self.hub_url = hub_url.rstrip("/")
        self.device = device
        self._session: Optional[aiohttp.ClientSession] = None
        self._ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self._running = False
        self._on_input: Optional[Callable[[bytes], Awaitable[None]]] = None
        self._on_resize: Optional[Callable[[int, int], Awaitable[None]]] = None
        self._token: Optional[str] = None

    async def connect(self) -> bool:
        """Connect to Hub and authenticate."""
        try:
            # Ensure we have a token
            self._token = await self._ensure_token()
            if not self._token:
                return False

            # Create terminal
            ssl_ctx = ssl.create_default_context()
            conn = aiohttp.TCPConnector(ssl=ssl_ctx)
            self._session = aiohttp.ClientSession(connector=conn)

            # Build WebSocket URL
            parsed = urlparse(self.hub_url)
            ws_scheme = "wss" if parsed.scheme == "https" else "ws"
            ws_url = f"{ws_scheme}://{parsed.netloc}/ws/device"

            # Connect with auth headers
            headers = {
                "Authorization": f"Bearer {self._token}",
                "X-Device-ID": self.device.id
            }

            self._ws = await self._session.ws_connect(ws_url, headers=headers)
            self._running = True

            print(f"[HubClient] Connected to {ws_url}")
            return True

        except Exception as e:
            print(f"[HubClient] Connection failed: {e}")
            return False

    async def _ensure_token(self) -> Optional[str]:
        """Get or obtain authentication token."""
        # Check cached token
        token = self.device.get_token()
        if token:
            return token

        # Try to register device
        token = await self._register_device()
        if token:
            self.device.set_token(token)
            return token

        # If already registered, authenticate
        token = await self._authenticate_device()
        if token:
            self.device.set_token(token)
            return token

        return None

    async def _register_device(self) -> Optional[str]:
        """Register device with Hub."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.hub_url}/api/devices/register"
                payload = {
                    "device_id": self.device.id,
                    "public_key": self.device.public_key,
                    "name": self.device.name
                }

                async with session.post(url, json=payload) as resp:
                    if resp.status == 409:  # Already exists
                        return None
                    if resp.status != 201:
                        print(f"[HubClient] Register failed: {resp.status}")
                        return None

                    data = await resp.json()
                    return data.get("token")

        except Exception as e:
            print(f"[HubClient] Register error: {e}")
            return None

    async def _authenticate_device(self) -> Optional[str]:
        """Authenticate with Hub using Ed25519 signature."""
        try:
            timestamp = int(time.time())
            message = f"auth:{self.device.id}:{timestamp}"
            signature = self.device.sign(message.encode())

            async with aiohttp.ClientSession() as session:
                url = f"{self.hub_url}/api/devices/auth"
                payload = {
                    "device_id": self.device.id,
                    "timestamp": timestamp,
                    "signature": signature.hex()
                }

                async with session.post(url, json=payload) as resp:
                    if resp.status != 200:
                        print(f"[HubClient] Auth failed: {resp.status}")
                        return None

                    data = await resp.json()
                    return data.get("token")

        except Exception as e:
            print(f"[HubClient] Auth error: {e}")
            return None

    async def send_output(self, data: bytes):
        """Send terminal output to Hub."""
        if not self._ws or self._ws.closed:
            return

        msg = {
            "type": "output",
            "data": data.hex(),
            "timestamp": int(time.time() * 1000)
        }
        await self._ws.send_json(msg)

    async def send_screen_content(self, lines: list, cursor_x: int, cursor_y: int, cols: int, rows: int):
        """Send screen content (for initial sync or screen refresh)."""
        if not self._ws or self._ws.closed:
            return

        msg = {
            "type": "screen",
            "lines": lines,
            "cursor_x": cursor_x,
            "cursor_y": cursor_y,
            "cols": cols,
            "rows": rows,
            "timestamp": int(time.time() * 1000)
        }
        await self._ws.send_json(msg)

    async def run_receive_loop(self):
        """Run loop to receive messages from Hub."""
        if not self._ws:
            return

        try:
            async for msg in self._ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    await self._handle_message(json.loads(msg.data))
                elif msg.type == aiohttp.WSMsgType.BINARY:
                    # Binary input data
                    if self._on_input:
                        await self._on_input(msg.data)
                elif msg.type == aiohttp.WSMsgType.ERROR:
                    print(f"[HubClient] WebSocket error: {self._ws.exception()}")
                    break

        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"[HubClient] Receive loop error: {e}")

    async def _handle_message(self, msg: Dict[str, Any]):
        """Handle incoming message from Hub."""
        msg_type = msg.get("type")

        if msg_type == "input":
            # Remote input
            if self._on_input:
                data = bytes.fromhex(msg.get("data", ""))
                await self._on_input(data)

        elif msg_type == "resize":
            # Remote resize request
            if self._on_resize:
                rows = msg.get("rows", 24)
                cols = msg.get("cols", 80)
                await self._on_resize(rows, cols)

        elif msg_type == "connect":
            # Client connected
            print(f"[HubClient] Remote client connected")

        elif msg_type == "disconnect":
            # Client disconnected
            print(f"[HubClient] Remote client disconnected")

    def on_input(self, callback: Callable[[bytes], Awaitable[None]]):
        """Set callback for remote input."""
        self._on_input = callback

    def on_resize(self, callback: Callable[[int, int], Awaitable[None]]):
        """Set callback for remote resize."""
        self._on_resize = callback

    async def close(self):
        """Close connection."""
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._session:
            await self._session.close()
        print("[HubClient] Disconnected")

    async def create_binding_code(self) -> Optional[Dict[str, Any]]:
        """Create a binding code for device pairing."""
        if not self._token:
            self._token = await self._ensure_token()
            if not self._token:
                return None

        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.hub_url}/api/bind/create"
                headers = {
                    "Authorization": f"Bearer {self._token}",
                    "X-Device-ID": self.device.id
                }

                async with session.post(url, headers=headers) as resp:
                    if resp.status != 200:
                        print(f"[HubClient] Create bind failed: {resp.status}")
                        return None

                    return await resp.json()

        except Exception as e:
            print(f"[HubClient] Create bind error: {e}")
            return None
