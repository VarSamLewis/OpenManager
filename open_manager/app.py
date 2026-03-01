"""Textual TUI for Open Manager."""

import logging
import os
from typing import TYPE_CHECKING

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.events import Key
from textual.reactive import reactive
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Header, Input, Label, Static

from open_manager.agent import AGENT_TYPES, AgentType, Session, Status, STATUS_ICONS
from open_manager.manager import Manager
from open_manager.logging import logger

if TYPE_CHECKING:
    from textual.message import Message


CSS = """
Screen {
    background: $surface;
}

#sidebar {
    width: 1fr;
    background: $panel;
    border-right: solid $primary;
    padding: 1;
}

#sidebar-header {
    color: $primary;
    text-style: bold;
    margin-bottom: 1;
}

#sidebar-header .badge {
    color: $warning;
    background: $panel-darken-2;
    padding: 0 1;
}

.session-item {
    padding: 0 1;
    margin: 0;
}

.session-item.waiting {
    color: $warning;
}

.session-item.running {
    color: $success;
}

.session-item.exited {
    color: $error;
}

.session-item .badge {
    color: $error;
    margin-left: 1;
}

#main-pane {
    padding: 1;
    border: solid $primary;
}

#waiting-section {
    margin-bottom: 1;
    height: auto;
}

#waiting-cards {
    height: auto;
}

#output-section {
    height: 100%;
}

#output-header {
    color: $primary;
    text-style: bold;
    margin-bottom: 1;
}

#output-view {
    height: 100%;
    background: $panel;
    border: solid $primary;
    padding: 1;
}

.section-header {
    color: $primary;
    text-style: bold;
    margin-bottom: 1;
}

.waiting-card {
    border: solid $warning;
    margin-bottom: 1;
    padding: 1;
    height: auto;
}

.waiting-card.focused {
    border: double $accent;
    background: $panel-darken-1;
}

.waiting-card-header {
    color: $accent;
    text-style: bold;
    margin-bottom: 1;
}

.waiting-card-content {
    color: $text;
    margin-bottom: 1;
}

.waiting-card-input {
    border: solid $primary;
    padding: 0 1;
    margin-top: 1;
}

.waiting-card-input Input {
    border: none;
    background: transparent;
}

.waiting-card-hint {
    color: $text-muted;
    text-style: italic;
}

#running-section {
    margin-top: 1;
}

.running-line {
    color: $text;
    padding: 0 1;
}

.running-line.focused {
    background: $panel-darken-1;
}

.running-line .status-icon {
    color: $success;
}

.running-line .status-icon.exited {
    color: $error;
}

.running-line .preview {
    color: $text-muted;
}

#agent-picker {
    align: center middle;
}

#picker-container {
    background: $surface;
    border: solid $primary;
    padding: 1 2;
    width: 50;
}

#picker-title {
    color: $primary;
    text-style: bold;
    text-align: center;
    margin-bottom: 1;
}

.agent-option {
    padding: 0 1;
}

.agent-option.selected {
    background: $primary-darken-2;
    color: $text;
}

#picker-footer {
    color: $text-muted;
    text-align: center;
    margin-top: 1;
}

#browse-screen {
    padding: 1;
}

#browse-header {
    color: $primary;
    text-style: bold;
    margin-bottom: 1;
}

#browse-terminal {
    height: 100%;
    background: $panel;
    border: solid $primary;
    padding: 1;
}

#browse-output {
    width: 100%;
    color: $text;
}

#browse-input-container {
    dock: bottom;
    height: 3;
    background: $panel-darken-2;
    padding: 1;
}

#browse-input {
    width: 100%;
}

#browse-input Input {
    background: $surface;
    border: solid $primary;
}

.terminal-output {
    width: 100%;
    color: $text;
}

#help-bar {
    dock: bottom;
    background: $panel-darken-2;
    color: $text-muted;
    padding: 0 1;
}

#dir-dropdown {
    background: $panel;
    border: solid $primary;
    padding: 0;
    margin-top: 1;
    max-height: 10;
}

.dir-option {
    padding: 0 1;
    margin: 0;
}

.dir-option.selected {
    background: $primary-darken-2;
    color: $text;
}
"""


class WaitingCard(Static):
    DEFAULT_CSS = CSS

    def __init__(
        self,
        session: Session,
        index: int,
        focused: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.session = session
        self.index = index
        self.focused = focused
        self.input_mode = False
        logger.debug(
            f"WaitingCard created: session={session.session_id}, index={index}, focused={focused}"
        )

    def compose(self) -> ComposeResult:
        logger.debug(f"WaitingCard.compose: session={self.session.session_id}")
        header_text = f"[{self.index}] {self.session.display_name}"
        yield Label(header_text, classes="waiting-card-header")
        content = self.session.last_lines(5)
        logger.debug(f"WaitingCard.compose: got {len(content)} chars of content")
        yield Static(content, classes="waiting-card-content")

        if self.focused and self.input_mode:
            logger.debug(f"WaitingCard.compose: input mode active")
            yield Input(placeholder="Type response...", id=f"card-input-{self.index}")
        else:
            hint = "press Enter to respond" if self.focused else "press Enter to focus"
            logger.debug(f"WaitingCard.compose: showing hint: {hint}")
            yield Label(hint, classes="waiting-card-hint")

    def update_content(self) -> None:
        logger.debug(f"WaitingCard.update_content: session={self.session.session_id}")
        content_widget = self.query_one(".waiting-card-content", Static)
        content_widget.update(self.session.last_lines(5))


class RunningLine(Static):
    DEFAULT_CSS = CSS

    def __init__(self, session: Session, focused: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.session = session
        self.focused = focused

    def compose(self) -> ComposeResult:
        icon = STATUS_ICONS.get(self.session.status, "●")
        icon_class = "" if self.session.status != Status.EXITED else "exited"
        preview = self.session.last_non_empty_line()[:60]
        if len(self.session.last_non_empty_line()) > 60:
            preview = preview + "..."

        classes = "running-line"
        if self.focused:
            classes = "running-line focused"

        yield Horizontal(
            Label(f"{icon}", classes=f"status-icon {icon_class}"),
            Label(f" {self.session.display_name} ", classes="name"),
            Label(preview, classes="preview"),
            classes=classes,
        )


class SessionItem(Static):
    DEFAULT_CSS = CSS

    def __init__(self, session: Session, **kwargs):
        super().__init__(**kwargs)
        self.session = session

    def compose(self) -> ComposeResult:
        icon = STATUS_ICONS.get(self.session.status, "●")
        status = self.session.get_status()
        status_class = status.value if isinstance(status, Status) else status

        badge = ""
        if status == Status.WAITING:
            badge = " !"

        yield Label(
            f"{icon} {self.session.display_name}{badge}",
            classes=f"session-item {status_class}",
        )


class AgentPicker(ModalScreen):
    DEFAULT_CSS = CSS

    BINDINGS = [
        ("escape", "cancel", "Cancel"),
        ("j", "down", "Down"),
        ("k", "up", "Up"),
        ("down", "down", "Down"),
        ("up", "up", "Up"),
        ("enter", "select", "Select"),
    ]

    selected_index = reactive(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.agents = AGENT_TYPES
        logger.info("AgentPicker opened")

    def compose(self) -> ComposeResult:
        logger.debug("AgentPicker.compose: building agent list")
        with Container(id="agent-picker"):
            with Vertical(id="picker-container"):
                yield Label("Launch Agent", id="picker-title")
                for i, agent in enumerate(self.agents):
                    prefix = "▸ " if i == self.selected_index else "  "
                    classes = (
                        "agent-option selected"
                        if i == self.selected_index
                        else "agent-option"
                    )
                    logger.debug(f"AgentPicker.compose: adding agent {agent.name}")
                    yield Label(
                        f"{prefix}{agent.name}  ({agent.command})", classes=classes
                    )
                yield Label(
                    "j/k: navigate • enter: select • esc: cancel", id="picker-footer"
                )

    def action_down(self) -> None:
        logger.debug(f"AgentPicker.action_down: moving from {self.selected_index}")
        self.selected_index = (self.selected_index + 1) % len(self.agents)
        logger.debug(f"AgentPicker.action_down: now at {self.selected_index}")
        self._update_selection()

    def action_up(self) -> None:
        logger.debug(f"AgentPicker.action_up: moving from {self.selected_index}")
        self.selected_index = (self.selected_index - 1) % len(self.agents)
        logger.debug(f"AgentPicker.action_up: now at {self.selected_index}")
        self._update_selection()

    def _update_selection(self) -> None:
        logger.debug(
            f"AgentPicker._update_selection: updating UI for index {self.selected_index}"
        )
        for i, label in enumerate(self.query(".agent-option")):
            is_selected = i == self.selected_index
            label.set_class(is_selected, "selected")
            agent = self.agents[i]
            prefix = "▸ " if is_selected else "  "
            label.update(f"{prefix}{agent.name}  ({agent.command})")

    def action_select(self) -> None:
        selected_agent = self.agents[self.selected_index]
        logger.info(f"AgentPicker.action_select: selected {selected_agent.name}")
        self.dismiss(selected_agent)

    def action_cancel(self) -> None:
        logger.info("AgentPicker.action_cancel: cancelled")
        self.dismiss(None)


class DirectoryPicker(ModalScreen):
    DEFAULT_CSS = CSS

    BINDINGS = [
        ("escape", "cancel", "Cancel"),
        ("up", "scroll_up", "Scroll Up"),
        ("down", "scroll_down", "Scroll Down"),
        ("enter", "select_dir", "Select"),
        ("tab", "toggle_dropdown", "Toggle Dropdown"),
    ]

    def __init__(self, agent_type: AgentType, **kwargs):
        super().__init__(**kwargs)
        self.agent_type = agent_type
        self.current_path = "."
        self.show_dropdown = False
        self.selected_index = 0
        self.directories = []
        logger.info(f"DirectoryPicker opened for {agent_type.name}")

    def compose(self) -> ComposeResult:
        logger.debug("DirectoryPicker.compose: updating directories and building UI")
        self.update_directories()
        with Container(id="agent-picker"):
            with Vertical(id="picker-container"):
                yield Label(
                    f"Working directory for {self.agent_type.name}", id="picker-title"
                )
                yield Input(
                    value=self.current_path,
                    placeholder="Directory path (default: current)",
                    id="dir-input",
                )
                if self.show_dropdown:
                    logger.debug(
                        f"DirectoryPicker.compose: showing dropdown with {len(self.directories)} dirs"
                    )
                    with VerticalScroll(id="dir-dropdown"):
                        for i, dir_name in enumerate(self.directories):
                            classes = (
                                "dir-option selected"
                                if i == self.selected_index
                                else "dir-option"
                            )
                            yield Label(f"  {dir_name}", classes=classes)
                yield Label(
                    "tab: toggle dropdown • enter: launch • esc: cancel",
                    id="picker-footer",
                )

    def update_directories(self) -> None:
        try:
            import os

            if os.path.isdir(self.current_path):
                dirs = [
                    d
                    for d in os.listdir(self.current_path)
                    if os.path.isdir(os.path.join(self.current_path, d))
                ]
                dirs.sort()
                self.directories = dirs
                logger.debug(
                    f"DirectoryPicker.update_directories: found {len(dirs)} dirs in {self.current_path}"
                )
            else:
                self.directories = []
                logger.debug(
                    f"DirectoryPicker.update_directories: {self.current_path} is not a directory"
                )
        except Exception as e:
            self.directories = []
            logger.error(f"DirectoryPicker.update_directories: error: {e}")

    def action_scroll_up(self) -> None:
        logger.debug(f"DirectoryPicker.action_scroll_up: index {self.selected_index}")
        if self.show_dropdown and self.directories:
            self.selected_index = (self.selected_index - 1) % len(self.directories)

    def action_scroll_down(self) -> None:
        logger.debug(f"DirectoryPicker.action_scroll_down: index {self.selected_index}")
        if self.show_dropdown and self.directories:
            self.selected_index = (self.selected_index + 1) % len(self.directories)

    def action_select_dir(self) -> None:
        logger.debug(
            f"DirectoryPicker.action_select_dir: selected {self.selected_index}"
        )
        if self.show_dropdown and self.directories:
            selected_dir = self.directories[self.selected_index]
            new_path = os.path.join(self.current_path, selected_dir)
            self.current_path = os.path.abspath(new_path)
            self.show_dropdown = False
            self.query_one("#dir-input", Input).value = self.current_path
            self.update_directories()

    def action_toggle_dropdown(self) -> None:
        logger.debug(
            f"DirectoryPicker.action_toggle_dropdown: toggled to {self.show_dropdown}"
        )
        self.show_dropdown = not self.show_dropdown
        if self.show_dropdown and self.directories:
            self.selected_index = 0

    def on_key(self, event: Key) -> None:
        logger.debug(f"DirectoryPicker.on_key: {event.key}")
        if event.key == "enter":
            input_widget = self.query_one("#dir-input", Input)
            logger.info(
                f"DirectoryPicker.on_key: selecting directory: {input_widget.value or '.'}"
            )
            self.dismiss(input_widget.value or ".")
        elif event.key == "escape":
            logger.info("DirectoryPicker.on_key: cancelled")
            self.dismiss(None)
        elif event.key == "backspace":
            if not self.show_dropdown:
                parts = self.current_path.split(os.sep)
                if len(parts) > 1:
                    self.current_path = os.sep.join(parts[:-1]) or "."
                    self.query_one("#dir-input", Input).value = self.current_path
                    self.update_directories()

    def action_cancel(self) -> None:
        logger.info("DirectoryPicker.action_cancel: cancelled")
        self.dismiss(None)


class BrowseScreen(Screen):
    DEFAULT_CSS = CSS

    BINDINGS = [
        ("escape", "back", "Back"),
        ("q", "back", "Back"),
        ("ctrl+c", "interrupt", "Interrupt"),
    ]

    _output = reactive("")

    def __init__(self, session: Session, **kwargs):
        super().__init__(**kwargs)
        self.session = session
        logger.info(f"BrowseScreen opened for {session.session_id}")

    def compose(self) -> ComposeResult:
        yield Label(f"Output: {self.session.display_name}", id="browse-header")
        with Vertical(id="browse-terminal"):
            yield Static(
                self.session.output(), id="browse-output", classes="terminal-output"
            )
        with Container(id="browse-input-container"):
            yield Input(
                placeholder="Type command and press Enter...", id="browse-input"
            )
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#browse-input", Input).focus()
        self._refresh_timer = self.set_interval(0.3, self._check_output)
        logger.info(f"BrowseScreen mounted for {self.session.session_id}")

    def on_unmount(self) -> None:
        if hasattr(self, "_refresh_timer"):
            self._refresh_timer.stop()
        logger.info(f"BrowseScreen unmounted for {self.session.session_id}")

    def _check_output(self) -> None:
        try:
            new_output = self.session.output()
            if new_output != self._output:
                self._output = new_output
        except Exception as e:
            logger.error(f"BrowseScreen._check_output error: {e}")

    def watch__output(self) -> None:
        try:
            output_widget = self.query_one("#browse-output", Static)
            output_widget.update(self._output)
        except Exception as e:
            logger.error(f"BrowseScreen.watch__output error: {e}")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "browse-input":
            text = event.value
            if text.strip():
                logger.info(f"BrowseScreen: sending input to session: {text[:50]}...")
                self.session.send_input(text)
            event.input.value = ""

    def action_back(self) -> None:
        self.app.pop_screen()

    def action_interrupt(self) -> None:
        logger.info("BrowseScreen: sending interrupt (Ctrl+C)")
        self.session.interrupt()


class HomeScreen(Screen):
    DEFAULT_CSS = CSS

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("n", "new_agent", "New Agent"),
        ("j", "next_card", "Next"),
        ("k", "prev_card", "Prev"),
        ("tab", "next_card", "Next"),
        ("enter", "enter_input", "Respond"),
        ("i", "enter_input", "Respond"),
        ("v", "view_output", "View"),
        ("c", "interrupt", "Interrupt"),
        ("x", "kill_agent", "Kill"),
        ("down", "next_running", "Next Running"),
        ("up", "prev_running", "Prev Running"),
    ]

    focused_index = reactive(0)
    focused_running_index = reactive(0)
    focused_output_index = reactive(0)
    input_mode = reactive(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._waiting_sessions: list[Session] = []
        self._running_sessions: list[Session] = []
        self._all_sessions: list[Session] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="sidebar"):
                yield Label("Sessions", id="sidebar-header")
                yield VerticalScroll(id="session-list")
            with Vertical(id="main-pane"):
                with Vertical(id="waiting-section"):
                    yield Label("", id="waiting-header", classes="section-header")
                    yield VerticalScroll(id="waiting-cards")
                with Vertical(id="output-section"):
                    yield Label(
                        "── output ──", id="output-header", classes="section-header"
                    )
                    yield VerticalScroll(id="output-view")
        yield Footer()

    def on_mount(self) -> None:
        logger.info("HomeScreen mounted, starting refresh timer")
        self._refresh_timer = self.set_interval(0.3, self.refresh_sessions)
        self._last_session_ids: set[str] = set()

    def refresh_sessions(self) -> None:
        app = self.app
        if not isinstance(app, OpenManagerApp):
            logger.warning("refresh_sessions: app is not OpenManagerApp")
            return

        all_sessions = app.manager.sessions()
        logger.debug(f"refresh_sessions: found {len(all_sessions)} sessions")

        current_session_ids = {s.session_id for s in all_sessions}

        # Only update UI if session list actually changed
        if current_session_ids == self._last_session_ids:
            logger.debug("refresh_sessions: no changes, skipping UI update")
            return

        logger.info(f"refresh_sessions: session list changed, updating UI")
        self._last_session_ids = current_session_ids

        self._waiting_sessions = [
            s for s in all_sessions if s.get_status() == Status.WAITING
        ]
        self._running_sessions = [
            s
            for s in all_sessions
            if s.get_status() in (Status.RUNNING, Status.STARTING, Status.EXITED)
        ]
        self._all_sessions = all_sessions

        logger.debug(
            f"refresh_sessions: {len(self._waiting_sessions)} waiting, {len(self._running_sessions)} running"
        )

        self._update_sidebar(all_sessions)
        self._update_waiting_cards()
        self._update_output_view()

        waiting_count = len(self._waiting_sessions)
        if waiting_count > 0:
            self.query_one("#sidebar-header", Label).update(
                f"Sessions  [badge]⚠ {waiting_count} need input[/badge]"
            )
        else:
            self.query_one("#sidebar-header", Label).update("Sessions")

    def _update_sidebar(self, sessions: list[Session]) -> None:
        logger.debug(f"_update_sidebar: updating with {len(sessions)} sessions")
        session_list = self.query_one("#session-list", VerticalScroll)
        session_list.remove_children()
        for session in sessions:
            session_list.mount(SessionItem(session))

    def _update_waiting_cards(self) -> None:
        logger.debug(
            f"_update_waiting_cards: {len(self._waiting_sessions)} waiting sessions"
        )
        waiting_cards = self.query_one("#waiting-cards", VerticalScroll)
        waiting_header = self.query_one("#waiting-header", Label)

        if self._waiting_sessions:
            waiting_header.update("── waiting for input ──")
            waiting_cards.remove_children()

            if self.focused_index >= len(self._waiting_sessions):
                self.focused_index = max(0, len(self._waiting_sessions) - 1)

            for i, session in enumerate(self._waiting_sessions):
                card = WaitingCard(
                    session,
                    i + 1,
                    focused=(i == self.focused_index and self.input_mode),
                )
                if i == self.focused_index:
                    card.input_mode = self.input_mode
                waiting_cards.mount(card)
        else:
            waiting_header.update("")
            waiting_cards.remove_children()

    def _update_output_view(self) -> None:
        logger.debug(f"_update_output_view: {len(self._all_sessions)} total sessions")

        output_view = self.query_one("#output-view", VerticalScroll)

        # Remove existing content first
        output_view.remove_children()

        # Ensure focused index is valid
        if self._all_sessions:
            if self.focused_output_index >= len(self._all_sessions):
                self.focused_output_index = max(0, len(self._all_sessions) - 1)

            session = self._all_sessions[self.focused_output_index]
            output = session.output()

            # Show session info and output
            output_view.mount(Static(f"Session: {session.display_name}\n\n{output}"))
        else:
            output_view.mount(Static("No sessions running"))

    def action_new_agent(self) -> None:
        if self.input_mode:
            return

        def on_agent_selected(agent_type: AgentType | None) -> None:
            if agent_type is None:
                return

            def on_directory_selected(directory: str | None) -> None:
                if directory is None:
                    return

                app = self.app
                if isinstance(app, OpenManagerApp):
                    app.manager.launch(agent_type, directory)
                    # Trigger immediate UI refresh
                    home_screen = app.screen
                    if isinstance(home_screen, HomeScreen):
                        home_screen.refresh_sessions()
                    logger.info(f"Launched {agent_type.name}, triggered UI refresh")

            self.app.push_screen(DirectoryPicker(agent_type), on_directory_selected)

        self.app.push_screen(AgentPicker(), on_agent_selected)

    def action_next_card(self) -> None:
        if self.input_mode:
            return
        if self._waiting_sessions:
            self.focused_index = (self.focused_index + 1) % len(self._waiting_sessions)
            self._update_waiting_cards()

    def action_prev_card(self) -> None:
        if self.input_mode:
            return
        if self._waiting_sessions:
            self.focused_index = (self.focused_index - 1) % len(self._waiting_sessions)
            self._update_waiting_cards()

    def action_next_running(self) -> None:
        logger.debug("action_next_running called")
        if self.input_mode:
            return
        if self._all_sessions:
            self.focused_output_index = (self.focused_output_index + 1) % len(
                self._all_sessions
            )
            logger.info(
                f"action_next_running: now at index {self.focused_output_index}"
            )
            self._update_output_view()

    def action_prev_running(self) -> None:
        logger.debug("action_prev_running called")
        if self.input_mode:
            return
        if self._all_sessions:
            self.focused_output_index = (self.focused_output_index - 1) % len(
                self._all_sessions
            )
            logger.info(
                f"action_prev_running: now at index {self.focused_output_index}"
            )
            self._update_output_view()

    def action_enter_input(self) -> None:
        if not self._waiting_sessions:
            return
        self.input_mode = True
        self._update_waiting_cards()
        self._focus_input()

    def _focus_input(self) -> None:
        cards = self.query(".waiting-card.focused")
        if cards:
            inputs = cards[0].query(Input)
            if inputs:
                inputs[0].focus()

    def action_view_output(self) -> None:
        logger.info("action_view_output called")
        if self.input_mode:
            logger.debug("action_view_output: input_mode is active, returning")
            return

        # Check waiting sessions first
        if self._waiting_sessions and self.focused_index < len(self._waiting_sessions):
            session = self._waiting_sessions[self.focused_index]
            logger.info(
                f"action_view_output: viewing output for waiting session {session.session_id}"
            )
            self.app.push_screen(BrowseScreen(session))
            return

        # Then check running sessions
        if self._running_sessions and self.focused_running_index < len(
            self._running_sessions
        ):
            session = self._running_sessions[self.focused_running_index]
            logger.info(
                f"action_view_output: viewing output for running session {session.session_id}"
            )
            self.app.push_screen(BrowseScreen(session))
            return

        logger.warning("action_view_output: no session to view")

    def action_interrupt(self) -> None:
        logger.info("action_interrupt called")
        # Check waiting sessions first
        if self._waiting_sessions and self.focused_index < len(self._waiting_sessions):
            session = self._waiting_sessions[self.focused_index]
            logger.info(
                f"action_interrupt: interrupting waiting session {session.session_id}"
            )
            session.interrupt()
            return

        # Then check running sessions
        if self._running_sessions and self.focused_running_index < len(
            self._running_sessions
        ):
            session = self._running_sessions[self.focused_running_index]
            logger.info(
                f"action_interrupt: interrupting running session {session.session_id}"
            )
            session.interrupt()
            return

        logger.warning("action_interrupt: no session to interrupt")

    def action_kill_agent(self) -> None:
        logger.info("action_kill_agent called")
        if self.input_mode:
            logger.debug("action_kill_agent: input_mode is active, returning")
            return

        # Check waiting sessions first
        if self._waiting_sessions and self.focused_index < len(self._waiting_sessions):
            session = self._waiting_sessions[self.focused_index]
            app = self.app
            if isinstance(app, OpenManagerApp):
                logger.info(
                    f"action_kill_agent: killing waiting session {session.session_id}"
                )
                app.manager.kill(session.session_id)
            return

        # Then check running sessions
        if self._running_sessions and self.focused_running_index < len(
            self._running_sessions
        ):
            session = self._running_sessions[self.focused_running_index]
            app = self.app
            if isinstance(app, OpenManagerApp):
                logger.info(
                    f"action_kill_agent: killing running session {session.session_id}"
                )
                app.manager.kill(session.session_id)
            return

        logger.warning("action_kill_agent: no session to kill")

    def on_key(self, event: Key) -> None:
        if self.input_mode:
            if event.key == "escape":
                self.input_mode = False
                self._update_waiting_cards()
                event.stop()
            return

        if event.key.isdigit() and int(event.key) >= 1 and int(event.key) <= 9:
            idx = int(event.key) - 1
            if idx < len(self._waiting_sessions):
                self.focused_index = idx
                self.input_mode = True
                self._update_waiting_cards()
                self._focus_input()
                event.stop()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if self._waiting_sessions and self.focused_index < len(self._waiting_sessions):
            session = self._waiting_sessions[self.focused_index]
            session.send_input(event.value)
            self.input_mode = False
            self._update_waiting_cards()


class OpenManagerApp(App):
    DEFAULT_CSS = CSS
    CSS = CSS
    BINDINGS = [("q", "quit", "Quit")]
    CSS_SIZE = None  # Auto-detect terminal size

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = Manager()

    def on_mount(self) -> None:
        self.push_screen(HomeScreen())

    def action_quit(self) -> None:
        self.manager.shutdown()
        self.exit()

    def on_resize(self) -> None:
        self.manager.resize_all(self.size.height, self.size.width)
