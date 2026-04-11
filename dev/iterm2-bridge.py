#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import json
import os
import signal
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

try:
    import iterm2  # type: ignore
except ModuleNotFoundError:
    iterm2 = None

DEFAULT_SOCKET = os.environ.get(
    "TERM_RELAY_ITERM2_BRIDGE_SOCKET", "/tmp/term-relay-iterm2.sock"
)


def encode_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def decode_b64(text: str) -> bytes:
    return base64.b64decode(text)


def parse_target_session_id(target: str) -> str:
    value = str(target or "").strip()
    if not value:
        return ""
    prefix = "iterm2://pane/"
    if value.startswith(prefix):
        return value[len(prefix) :].strip()
    return value


def _as_size(obj: Any) -> tuple[int, int]:
    if obj is None:
        return 0, 0
    cols = int(
        getattr(obj, "width", 0) or getattr(obj, "cols", 0) or getattr(obj, "columns", 0)
    )
    rows = int(
        getattr(obj, "height", 0) or getattr(obj, "rows", 0) or getattr(obj, "lines", 0)
    )
    return rows, cols


def _render_screen(screen: Any) -> tuple[int, int, bytes]:
    rows = int(getattr(screen, "number_of_lines", 0) or 0)
    cols = int(getattr(screen, "number_of_columns", 0) or 0)
    cursor_x = int(getattr(screen, "cursor_x", 0) or 0)
    cursor_y = int(getattr(screen, "cursor_y", 0) or 0)

    lines: list[str] = []
    for idx in range(max(rows, 0)):
        try:
            line_obj = screen.line(idx)
            line_text = str(getattr(line_obj, "string", "") or "")
        except Exception:
            line_text = ""
        lines.append(line_text.rstrip("\n"))

    body = "\n".join(lines).encode("utf-8", "replace")
    cursor = f"\x1b[{cursor_y + 1};{cursor_x + 1}H".encode("ascii")
    # Full repaint model (minimal bridge): clear + redraw + restore cursor.
    return rows, cols, b"\x1b[H\x1b[2J" + body + cursor


class BridgeSession:
    def __init__(
        self,
        *,
        session: Any,
        requested_rows: int,
        requested_cols: int,
        on_output: Callable[[bytes], Awaitable[None]],
    ):
        self.session = session
        self.rows = requested_rows if requested_rows > 0 else 24
        self.cols = requested_cols if requested_cols > 0 else 80

        self._on_output = on_output
        self._streamer_cm = None
        self._streamer = None
        self._pump_task: Optional[asyncio.Task] = None
        self._closed = False
        self._last_render: Optional[bytes] = None

    async def start(self) -> None:
        await self.resize(self.rows, self.cols)
        self._streamer_cm = self.session.get_screen_streamer(want_contents=True)
        self._streamer = await self._streamer_cm.__aenter__()

        # Try to publish an initial snapshot so relay has something to render.
        try:
            screen = await asyncio.wait_for(self._streamer.async_get(), timeout=1.0)
            if screen is not None:
                await self._forward_screen(screen, force=True)
        except asyncio.TimeoutError:
            pass

        self._pump_task = asyncio.create_task(self._pump_output_loop())

    async def write_input(self, data: bytes) -> None:
        if not data:
            return
        text = data.decode("utf-8", errors="ignore")
        if not text:
            text = data.decode("latin-1", errors="ignore")
        if text:
            await self.session.async_send_text(text)

    async def resize(self, rows: int, cols: int) -> None:
        if rows > 0:
            self.rows = rows
        if cols > 0:
            self.cols = cols
        if rows <= 0 or cols <= 0:
            return

        size = iterm2.util.Size(cols, rows)
        # iTerm2 API behavior differs by object/session mode. Try common options.
        for owner in (
            self.session,
            getattr(self.session, "tab", None),
            getattr(self.session, "window", None),
        ):
            if owner is None:
                continue
            for method_name in ("async_set_grid_size", "async_set_size"):
                method = getattr(owner, method_name, None)
                if callable(method):
                    try:
                        await method(size)
                        return
                    except Exception:
                        pass

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True

        if self._pump_task is not None:
            self._pump_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._pump_task
            self._pump_task = None

        if self._streamer_cm is not None:
            with contextlib.suppress(Exception):
                await self._streamer_cm.__aexit__(None, None, None)
            self._streamer_cm = None
            self._streamer = None

    async def _pump_output_loop(self) -> None:
        try:
            while True:
                if self._streamer is None:
                    return
                screen = await self._streamer.async_get()
                if screen is None:
                    continue
                await self._forward_screen(screen)
        except asyncio.CancelledError:
            raise
        except Exception:
            return

    async def _forward_screen(self, screen: Any, *, force: bool = False) -> None:
        rows, cols, render = _render_screen(screen)
        if rows > 0:
            self.rows = rows
        if cols > 0:
            self.cols = cols
        if not force and self._last_render == render:
            return
        self._last_render = render
        await self._on_output(render)


class Iterm2Backend:
    def __init__(self, app: Any):
        self.app = app

    async def list_targets(self) -> list[dict[str, Any]]:
        targets: list[dict[str, Any]] = []
        for win_idx, tab_idx, sess_idx, window, tab, session in self._iter_sessions():
            session_id = str(getattr(session, "session_id", "") or "")
            if not session_id:
                continue
            rows, cols = _as_size(getattr(session, "preferred_size", None))
            if rows <= 0 or cols <= 0:
                grid_rows, grid_cols = _as_size(getattr(session, "grid_size", None))
                if grid_rows > 0:
                    rows = grid_rows
                if grid_cols > 0:
                    cols = grid_cols
            title = str(
                getattr(session, "name", "")
                or getattr(session, "session_name", "")
                or f"window:{win_idx} tab:{tab_idx} session:{sess_idx}"
            )
            window_id = str(getattr(window, "window_id", "") or "")
            tab_id = str(getattr(tab, "tab_id", "") or "")
            window_title = str(getattr(window, "window_title", "") or "")
            tab_title = str(getattr(tab, "name", "") or "")
            if not tab_title:
                tab_current = getattr(tab, "current_session", None)
                tab_title = str(getattr(tab_current, "name", "") or "")

            targets.append(
                {
                    "id": session_id,
                    "target": f"iterm2://pane/{session_id}",
                    "title": title,
                    "rows": rows,
                    "cols": cols,
                    "window_index": win_idx,
                    "tab_index": tab_idx,
                    "session_index": sess_idx,
                    "window_id": window_id,
                    "tab_id": tab_id,
                    "window_title": window_title,
                    "tab_title": tab_title,
                }
            )
        return targets

    async def attach(
        self,
        *,
        target: str,
        rows: int,
        cols: int,
        on_output: Callable[[bytes], Awaitable[None]],
    ) -> BridgeSession:
        session_id = parse_target_session_id(target)
        if not session_id:
            raise RuntimeError("target is required")
        session = self._find_session(session_id)
        if session is None:
            raise RuntimeError(f"terminal not found: {session_id}")

        bridge_session = BridgeSession(
            session=session,
            requested_rows=rows,
            requested_cols=cols,
            on_output=on_output,
        )
        await bridge_session.start()
        return bridge_session

    def _iter_sessions(self):
        windows = list(getattr(self.app, "terminal_windows", []) or [])
        for win_idx, window in enumerate(windows):
            tabs = list(getattr(window, "tabs", []) or [])
            for tab_idx, tab in enumerate(tabs):
                sessions = list(getattr(tab, "sessions", []) or [])
                for sess_idx, session in enumerate(sessions):
                    yield win_idx, tab_idx, sess_idx, window, tab, session

    def _find_session(self, session_id: str) -> Any:
        for _, _, _, _, _, session in self._iter_sessions():
            if str(getattr(session, "session_id", "") or "") == session_id:
                return session
        return None


@dataclass
class ClientState:
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    session: Optional[BridgeSession] = None


class BridgeService:
    def __init__(self, *, backend: Iterm2Backend, socket_path: str):
        self.backend = backend
        self.socket_path = socket_path
        self._server: Optional[asyncio.AbstractServer] = None
        self._stopping = False
        self._clients: set[asyncio.Task] = set()

    async def start(self) -> None:
        path = Path(self.socket_path)
        if path.exists():
            if path.is_socket() or path.is_file():
                path.unlink()
            else:
                raise RuntimeError(f"socket path exists and is not removable: {path}")

        self._server = await asyncio.start_unix_server(
            self._handle_client,
            path=self.socket_path,
        )
        os.chmod(self.socket_path, 0o600)
        print(f"[iterm2-bridge] listening on {self.socket_path}", flush=True)

    async def stop(self) -> None:
        if self._stopping:
            return
        self._stopping = True

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        if self._clients:
            tasks = list(self._clients)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        with contextlib.suppress(FileNotFoundError):
            Path(self.socket_path).unlink()

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._clients.add(task)

        state = ClientState(reader=reader, writer=writer)
        write_lock = asyncio.Lock()

        async def send_frame(frame: dict[str, Any]) -> None:
            payload = (json.dumps(frame, separators=(",", ":")) + "\n").encode("utf-8")
            async with write_lock:
                if writer.is_closing():
                    return
                writer.write(payload)
                await writer.drain()

        async def send_output(data: bytes) -> None:
            if not data:
                return
            await send_frame({"type": "output", "data_b64": encode_b64(data)})

        try:
            while True:
                line = await reader.readline()
                if not line:
                    return
                try:
                    frame = json.loads(line.decode("utf-8", "replace"))
                except json.JSONDecodeError:
                    continue
                if not isinstance(frame, dict):
                    continue

                msg_type = str(frame.get("type") or "").strip()
                if not msg_type:
                    continue

                try:
                    if msg_type == "list_targets":
                        targets = await self.backend.list_targets()
                        await send_frame({"type": "targets", "targets": targets})
                        continue

                    if msg_type == "attach":
                        if state.session is not None:
                            await state.session.close()
                            state.session = None

                        command = frame.get("command") or []
                        target = str(frame.get("target") or "").strip()
                        if not target and isinstance(command, list) and command:
                            target = str(command[0] or "").strip()

                        rows = int(frame.get("rows") or 24)
                        cols = int(frame.get("cols") or 80)
                        attached = await self.backend.attach(
                            target=target,
                            rows=rows,
                            cols=cols,
                            on_output=send_output,
                        )
                        state.session = attached
                        await send_frame(
                            {
                                "type": "attached",
                                "rows": attached.rows,
                                "cols": attached.cols,
                            }
                        )
                        continue

                    if msg_type == "input":
                        if state.session is None:
                            raise RuntimeError("no attached terminal")
                        data_b64 = str(frame.get("data_b64") or "")
                        if not data_b64:
                            continue
                        data = decode_b64(data_b64)
                        await state.session.write_input(data)
                        continue

                    if msg_type == "resize":
                        if state.session is None:
                            raise RuntimeError("no attached terminal")
                        rows = int(frame.get("rows") or 0)
                        cols = int(frame.get("cols") or 0)
                        await state.session.resize(rows, cols)
                        continue

                    if msg_type == "detach":
                        if state.session is not None:
                            await state.session.close()
                            state.session = None
                        return
                except Exception as err:
                    await send_frame({"type": "error", "message": str(err)})
        finally:
            if state.session is not None:
                await state.session.close()
                state.session = None
            with contextlib.suppress(Exception):
                writer.close()
                await writer.wait_closed()
            if task is not None:
                self._clients.discard(task)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Minimal iTerm2 bridge service for term-relay extensions."
    )
    parser.add_argument(
        "--socket",
        default=DEFAULT_SOCKET,
        help=f"unix socket path (default: {DEFAULT_SOCKET})",
    )
    return parser.parse_args(argv)


async def run_bridge(connection: Any, socket_path: str) -> None:
    app = await iterm2.async_get_app(connection)
    backend = Iterm2Backend(app)
    service = BridgeService(backend=backend, socket_path=socket_path)
    await service.start()

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _request_stop() -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _request_stop)

    try:
        await stop_event.wait()
    finally:
        await service.stop()


def main() -> int:
    args = parse_args(sys.argv[1:])
    if iterm2 is None:
        print(
            "error: missing iterm2 package. Run this script via iTerm2 runtime, e.g.:\n"
            "  it2run dev/iterm2-bridge.py",
            file=sys.stderr,
        )
        return 1

    async def _main(connection: Any) -> None:
        await run_bridge(connection, args.socket)

    iterm2.run_forever(_main)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
