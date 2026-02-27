"""Session lifecycle management."""

import logging
import threading
from collections.abc import Callable

from open_manager.agent import AgentType, Session
from open_manager.logging import logger


class Manager:
    def __init__(self):
        self._sessions: dict[str, Session] = {}
        self._next_id = 1
        self._lock = threading.Lock()
        self._on_session_change: Callable[[Session], None] | None = None
        logger.info("Manager initialized")

    def set_on_session_change(self, callback: Callable[[Session], None] | None) -> None:
        logger.debug(f"Manager.set_on_session_change: callback set to {callback}")
        self._on_session_change = callback

    def launch(
        self,
        agent_type: AgentType,
        directory: str,
        rows: int = 80,
        cols: int = 250,
    ) -> Session:
        with self._lock:
            session_id = f"om-{self._next_id}"
            self._next_id += 1
            logger.info(
                f"Manager.launch: launching {agent_type.name} in {directory} as {session_id}"
            )

            def on_output(data: str) -> None:
                if self._on_session_change:
                    self._on_session_change(session)

            session = Session(
                session_id=session_id,
                agent_type=agent_type,
                directory=directory,
                on_output=on_output,
            )
            self._sessions[session_id] = session
            logger.info(
                f"Manager.launch: session {session_id} created, starting process"
            )
            session.start(rows=rows, cols=cols)
            logger.info(f"Manager.launch: session {session_id} started successfully")
            return session

    def kill(self, session_id: str) -> bool:
        logger.info(f"Manager.kill: attempting to kill {session_id}")
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                logger.warning(f"Manager.kill: session {session_id} not found")
                return False
            session.kill()
            del self._sessions[session_id]
            logger.info(f"Manager.kill: session {session_id} killed successfully")
            return True

    def get(self, session_id: str) -> Session | None:
        session = self._sessions.get(session_id)
        logger.debug(
            f"Manager.get: retrieved session {session_id}: {session is not None}"
        )
        return session

    def sessions(self) -> list[Session]:
        with self._lock:
            sessions = list(self._sessions.values())
            logger.debug(f"Manager.sessions: returning {len(sessions)} sessions")
            return sessions

    def waiting_sessions(self) -> list[Session]:
        sessions = [s for s in self.sessions() if s.get_status() == "waiting"]
        logger.debug(f"Manager.waiting_sessions: {len(sessions)} waiting")
        return sessions

    def running_sessions(self) -> list[Session]:
        sessions = [
            s
            for s in self.sessions()
            if s.get_status() in ("running", "starting", "exited")
        ]
        logger.debug(f"Manager.running_sessions: {len(sessions)} running")
        return sessions

    def resize_all(self, rows: int, cols: int) -> None:
        logger.debug(f"Manager.resize_all: resizing all sessions to {rows}x{cols}")
        for session in self.sessions():
            session.resize(rows, cols)

    def shutdown(self) -> None:
        logger.info("Manager.shutdown: shutting down all sessions")
        with self._lock:
            for session in self._sessions.values():
                logger.debug(
                    f"Manager.shutdown: interrupting session {session.session_id}"
                )
                session.interrupt()
            import time

            time.sleep(0.2)
            for session in self._sessions.values():
                logger.debug(f"Manager.shutdown: killing session {session.session_id}")
                session.kill()
            self._sessions.clear()
            logger.info("Manager.shutdown: all sessions shut down")
