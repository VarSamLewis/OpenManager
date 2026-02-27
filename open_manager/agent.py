"""Agent session management with PTY, ring buffer, and status detection."""

import logging
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from ptyprocess import PtyProcessUnicode

from open_manager.logging import logger


class Status(Enum):
    STARTING = "starting"
    RUNNING = "running"
    WAITING = "waiting"
    EXITED = "exited"


STATUS_ICONS = {
    Status.STARTING: "▷",
    Status.RUNNING: "●",
    Status.WAITING: "◐",
    Status.EXITED: "◦",
}


@dataclass
class AgentType:
    name: str
    command: str
    prompt_patterns: list[str]


AGENT_TYPES: list[AgentType] = [
    AgentType("Claude Code", "claude", [r"> ", r"Claude >"]),
    AgentType("OpenCode", "opencode", [r"> ", r"\$ "]),
    AgentType("Aider", "aider", [r"aider> ", r"\(aider\)"]),
    AgentType("Codex", "codex", [r"> "]),
    AgentType("Gemini CLI", "gemini", [r"> ", r"❯ "]),
    AgentType("Test Agent", "python3 test_agent.py", [r"> "]),
]

RING_BUFFER_SIZE = 256 * 1024  # 256KB
STABLE_THRESHOLD_WAITING = 0.1  # 100ms - faster prompt detection
STABLE_THRESHOLD_FALLBACK = 0.5  # 500ms - faster fallback detection


class RingBuffer:
    def __init__(self, max_size: int = RING_BUFFER_SIZE):
        self._buffer: list[str] = []
        self._size = 0
        self._max_size = max_size
        self._lock = threading.Lock()
        logger.debug(f"RingBuffer initialized with max size: {max_size} bytes")

    def append(self, data: str) -> None:
        with self._lock:
            self._buffer.append(data)
            self._size += len(data)
            while self._size > self._max_size and self._buffer:
                removed = self._buffer.pop(0)
                self._size -= len(removed)
            logger.debug(
                f"RingBuffer append: added {len(data)} bytes, total size: {self._size} bytes"
            )

    def get(self) -> str:
        with self._lock:
            content = "".join(self._buffer)
            logger.debug(f"RingBuffer get: returning {len(content)} bytes")
            return content

    def last_lines(self, n: int) -> str:
        with self._lock:
            content = "".join(self._buffer)
            lines = content.split("\n")
            non_empty = [line for line in lines if line.strip()]
            result = "\n".join(non_empty[-n:]) if non_empty else ""
            logger.debug(
                f"RingBuffer last_lines: requested {n} lines, returned {len(non_empty[-n:]) if non_empty else 0} lines"
            )
            return result

    def last_non_empty_line(self) -> str:
        with self._lock:
            content = "".join(self._buffer)
            lines = content.split("\n")
            for line in reversed(lines):
                if line.strip():
                    logger.debug(
                        f"RingBuffer last_non_empty_line: found line with {len(line)} characters"
                    )
                    return line
            logger.debug("RingBuffer last_non_empty_line: no non-empty lines found")
            return ""

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()
            self._size = 0
            logger.debug("RingBuffer cleared")


class Session:
    def __init__(
        self,
        session_id: str,
        agent_type: AgentType,
        directory: str,
        on_output: Callable[[str], None] | None = None,
    ):
        self.session_id = session_id
        self.agent_type = agent_type
        self.directory = directory
        self._on_output = on_output
        self._process: PtyProcessUnicode | None = None
        self._buffer = RingBuffer()
        self._status = Status.STARTING
        self._last_change_time = time.time()
        self._last_output_hash = 0
        self._reader_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._compiled_patterns = [
            re.compile(p + r"\s*$\n*") for p in agent_type.prompt_patterns
        ]
        logger.info(
            f"Session {session_id} created for {agent_type.name} in {directory}"
        )

    @property
    def status(self) -> Status:
        return self._status

    @property
    def display_name(self) -> str:
        import os

        short_dir = self.directory.replace(os.path.expanduser("~"), "~")
        return f"{self.agent_type.name} — {short_dir}"

    def start(self, rows: int = 40, cols: int = 120) -> None:
        import os

        env = os.environ.copy()
        env["TERM"] = "xterm-256color"

        logger.info(
            f"Starting session {self.session_id} with command: {self.agent_type.command}"
        )
        logger.debug(f"Working directory: {self.directory}")
        logger.debug(f"Environment: TERM={env.get('TERM')}")

        try:
            self._process = PtyProcessUnicode.spawn(
                self.agent_type.command.split(),
                cwd=self.directory,
                env=env,
                dimensions=(rows, cols),
            )
            logger.info(f"Session {self.session_id} started successfully")
        except Exception as e:
            logger.error(f"Failed to start session {self.session_id}: {e}")
            raise

        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()
        logger.debug(f"Reader thread started for session {self.session_id}")

    def _reader_loop(self) -> None:
        logger.debug(f"Reader loop started for session {self.session_id}")
        while not self._stop_event.is_set() and self._process is not None:
            try:
                data = self._process.read(4096)
                if data:
                    self._buffer.append(data)
                    self._last_change_time = time.time()
                    if self._on_output:
                        self._on_output(data)
                    logger.debug(
                        f"Read {len(data)} bytes from session {self.session_id}"
                    )
            except EOFError:
                self._status = Status.EXITED
                logger.info(f"Session {self.session_id} ended with EOF")
                break
            except OSError as e:
                self._status = Status.EXITED
                logger.error(f"Session {self.session_id} error: {e}")
                break
        logger.debug(f"Reader loop exiting for session {self.session_id}")

    def resize(self, rows: int, cols: int) -> None:
        if self._process is not None:
            try:
                self._process.setwinsize(rows, cols)
                logger.debug(f"Resized session {self.session_id} to {rows}x{cols}")
            except Exception as e:
                logger.error(f"Failed to resize session {self.session_id}: {e}")

    def send_input(self, text: str) -> None:
        logger.info(
            f"Sending input to session {self.session_id}: {text[:100]}{'...' if len(text) > 100 else ''}"
        )
        self.send_raw((text + "\n").encode())

    def send_raw(self, data: bytes) -> None:
        if self._process is not None:
            try:
                self._process.write(data.decode("utf-8"))
                logger.debug(
                    f"Sent raw data to session {self.session_id}: {len(data)} bytes"
                )
            except OSError as e:
                logger.error(
                    f"Failed to send raw data to session {self.session_id}: {e}"
                )

    def interrupt(self) -> None:
        logger.info(f"Interrupting session {self.session_id}")
        self.send_raw(b"\x03")

    def kill(self) -> None:
        logger.info(f"Killing session {self.session_id}")
        self._stop_event.set()
        if self._process is not None:
            try:
                self._process.terminate()
                logger.debug(f"Terminated session {self.session_id}")
            except OSError as e:
                logger.error(f"Failed to terminate session {self.session_id}: {e}")
            try:
                self._process.close()
                logger.debug(f"Closed session {self.session_id}")
            except OSError as e:
                logger.error(f"Failed to close session {self.session_id}: {e}")
            self._process = None

    def is_alive(self) -> bool:
        if self._process is None:
            return False
        alive = self._process.isalive()
        logger.debug(f"Session {self.session_id} is_alive: {alive}")
        return alive

    def output(self) -> str:
        content = self._buffer.get()
        logger.debug(f"Session {self.session_id} output: {len(content)} bytes")
        return content

    def last_lines(self, n: int) -> str:
        result = self._buffer.last_lines(n)
        if result:
            lines = result.split("\n")
            logger.debug(
                f"Session {self.session_id} last_lines: requested {n} lines, returned {len(lines)} lines"
            )
        else:
            logger.debug(
                f"Session {self.session_id} last_lines: requested {n} lines, returned 0 lines"
            )
        return result

    def last_non_empty_line(self) -> str:
        result = self._buffer.last_non_empty_line()
        logger.debug(
            f"Session {self.session_id} last_non_empty_line: returned line with {len(result)} characters"
        )
        return result

    def get_status(self) -> Status:
        if not self.is_alive():
            logger.debug(f"Session {self.session_id} is not alive, returning EXITED")
            return Status.EXITED

        if self._status == Status.EXITED:
            return Status.EXITED

        current_output = self._buffer.get()
        current_hash = hash(current_output)

        if current_hash != self._last_output_hash:
            self._last_output_hash = current_hash
            self._last_change_time = time.time()
            self._status = Status.RUNNING
            logger.debug(f"Session {self.session_id} status changed to RUNNING")
            return Status.RUNNING

        time_since_change = time.time() - self._last_change_time

        last_line = self._buffer.last_non_empty_line()
        for pattern in self._compiled_patterns:
            if pattern.search(last_line):
                if time_since_change >= STABLE_THRESHOLD_WAITING:
                    self._status = Status.WAITING
                    logger.info(f"Session {self.session_id} status changed to WAITING")
                    return Status.WAITING

        if time_since_change >= STABLE_THRESHOLD_FALLBACK:
            self._status = Status.WAITING
            logger.info(
                f"Session {self.session_id} status changed to WAITING (fallback)"
            )
            return Status.WAITING

        self._status = Status.RUNNING
        return Status.RUNNING
