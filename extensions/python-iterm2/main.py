#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from python_sdk import (  # noqa: E402
    SingleSessionRPCServer,
    build_hello,
    start_iterm2_socket_session,
)

DEFAULT_BRIDGE_SOCKET = os.environ.get(
    "TERM_RELAY_ITERM2_BRIDGE_SOCKET", "/tmp/term-relay-iterm2.sock"
)


def start_session(params, emit_output, emit_exit):
    return start_iterm2_socket_session(
        params,
        emit_output,
        emit_exit,
        default_socket_path=DEFAULT_BRIDGE_SOCKET,
    )


def main() -> int:
    hello = build_hello(
        ext_id="com.termrelay.python.iterm2",
        name="Term Relay Python iTerm2 Attach Extension",
        version="0.1.0",
        capabilities={
            "can_spawn": False,
            "can_attach": True,
            "can_takeover": True,
            "can_list_targets": False,
            "has_history_snapshot": False,
            "has_native_layout_events": True,
            "supports_shared_input": True,
            "supports_controller_resize": True,
            "supports_restore_on_stop": True,
        },
    )
    return SingleSessionRPCServer(
        hello_payload=hello,
        start_session=start_session,
    ).run()


if __name__ == "__main__":
    raise SystemExit(main())
