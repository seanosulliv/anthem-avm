"""Asyncio client for the Anthem MRX x40 / AVM 70 / AVM 90 IP control protocol.

Messages are ASCII, terminated by ";", on TCP port 14999. This module has no
Home Assistant dependencies so it can be tested on its own.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 14999

# Timeouts, in seconds. The receiver is on the local network, so replies take
# milliseconds; these allow for a congested wifi link and nothing more.
CONNECT_TIMEOUT = 4.0
REPLY_TIMEOUT = 3.0
# How often to check the connection is alive (one tiny query).
HEARTBEAT_INTERVAL = 15.0
# How often to reread everything. The receiver announces its own changes, so
# this is only a safety net. It is shortened if announcements are switched off.
REFRESH_INTERVAL = 60.0
REFRESH_INTERVAL_NO_PUSH = 20.0
MAX_RECONNECT_DELAY = 30.0
ZONES = (1, 2)
MAX_INPUTS = 30

SOUND_MODES = {
    0: "None",
    1: "AnthemLogic-Cinema",
    2: "AnthemLogic-Music",
    3: "Dolby Surround",
    4: "DTS Neural:X",
    5: "DTS Virtual:X",
    6: "All Channel Stereo",
    7: "Mono",
    8: "All Channel Mono",
}

DOLBY_MODES = {0: "None", 1: "Movie", 2: "Music", 3: "Night"}

# Codes for Z1SIM, in the order the receiver's own web page lists them.
REMOTE_KEYS = {
    **{str(digit): digit for digit in range(10)},
    **{
        name: code
        for code, name in enumerate(
            (
                "power_on", "power_off", "setup", "input", "mode", "dim",
                "level", "info", "up", "down", "left", "right", "select",
                "page_up", "page_down", "volume_up", "volume_down", "mute",
                "last", "tone", "bass", "treble", "lip_sync", "balance",
                "dynamics", "clear", "preset",
            ),
            start=10,
        )
    },
}

# Speaker level trims: protocol suffix -> name
LEVEL_CHANNELS = {
    "1": "subwoofer",
    "5": "front",
    "6": "front_wide",
    "7": "center",
    "8": "surround",
    "9": "back",
    "A": "height_1",
    "B": "height_2",
    "C": "height_3",
    "D": "lfe",
}

_STATIC_KEYS = ("IDM", "IDS", "EMAC", "GSN", "GCDN", "ICN")
_GLOBAL_KEYS = ("GCFPB", "GCMMV", "GCZ2MMV", "GCTXS")
_ZONE_KEYS = ("POW", "VOL", "PVOL", "MUT", "INP")
_MAIN_ONLY_KEYS = (
    "ALM", "BAL", "TON0", "TON1", "AIN", "AIR", "SRT", "IRH", "IRV",
    *(f"LEV{channel}" for channel in LEVEL_CHANNELS),
)
_INPUT_KEYS = ("IN", "ARC", "DV", "LS")


def _all_keys() -> list[str]:
    keys = [*_STATIC_KEYS, *_GLOBAL_KEYS]
    keys += [f"Z{zone}{key}" for zone in ZONES for key in _ZONE_KEYS]
    keys += [f"Z1{key}" for key in _MAIN_ONLY_KEYS]
    keys += [f"IS{n}{key}" for n in range(1, MAX_INPUTS + 1) for key in _INPUT_KEYS]
    # Longest first, so a short key can never swallow a longer one.
    return sorted(keys, key=len, reverse=True)


_KNOWN_KEYS = _all_keys()


def parse_message(message: str) -> tuple[str, str] | None:
    """Split a message such as "Z1VOL-48.0" into ("Z1VOL", "-48.0")."""
    for key in _KNOWN_KEYS:
        if message.startswith(key):
            return key, message[len(key):]
    return None


class AvmError(Exception):
    """Base error."""


class AvmConnectionError(AvmError):
    """The receiver cannot be reached."""


class AvmCommandError(AvmError):
    """The receiver rejected a command."""


_ERROR_REASONS = {
    "!I": "not recognised",
    "!R": "value out of range",
    "!E": "could not be executed",
    "!Z": "ignored because the zone is off",
}


class AvmClient:
    """Keeps one connection open and mirrors the receiver's state."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        heartbeat_interval: float = HEARTBEAT_INTERVAL,
        refresh_interval: float = REFRESH_INTERVAL,
        timeout: float = REPLY_TIMEOUT,
        connect_timeout: float = CONNECT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = port
        self.state: dict[str, str] = {}
        self._heartbeat_interval = heartbeat_interval
        self._refresh_interval = refresh_interval
        self._timeout = timeout
        self._connect_timeout = connect_timeout
        self._settle_again = False
        self.settle_delay = 1.0  # let a burst of changes finish
        self.settle_again_delay = 4.0  # a receiver powering on is slow to settle
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task | None = None
        self._run_task: asyncio.Task | None = None
        self._refresh_now = asyncio.Event()
        self._listeners: list[Callable[[], None]] = []
        self._waiters: list[tuple[str, str | None, asyncio.Future]] = []
        self._command_lock = asyncio.Lock()

    # -- state helpers -------------------------------------------------

    @property
    def connected(self) -> bool:
        return self._writer is not None

    def get_int(self, key: str) -> int | None:
        try:
            return int(self.state[key])
        except (KeyError, ValueError):
            return None

    def get_float(self, key: str) -> float | None:
        try:
            return float(self.state[key])
        except (KeyError, ValueError):
            return None

    def is_on(self, zone: int) -> bool:
        return self.state.get(f"Z{zone}POW") == "1"

    def inputs(self) -> dict[int, str]:
        """Input number -> unique display name."""
        result: dict[int, str] = {}
        for n in range(1, (self.get_int("ICN") or 0) + 1):
            name = self.state.get(f"IS{n}IN") or f"Input {n}"
            if name in result.values():
                name = f"{name} ({n})"
            result[n] = name
        return result

    def add_listener(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(callback)

        def remove() -> None:
            with contextlib.suppress(ValueError):
                self._listeners.remove(callback)

        return remove

    def _notify(self) -> None:
        for callback in list(self._listeners):
            try:
                callback()
            except Exception:  # noqa: BLE001 - one listener must not stop the rest
                _LOGGER.exception("Error in a state listener")

    # -- lifecycle -----------------------------------------------------

    async def start(self) -> None:
        """Connect, load the initial state, then maintain the connection."""
        try:
            await self._connect()
            await self.refresh(full=True)
        except BaseException:  # includes cancellation while Home Assistant sets up
            await self._disconnect()
            raise
        self._run_task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._run_task:
            self._run_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._run_task
            self._run_task = None
        await self._disconnect()

    async def _connect(self) -> None:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self._connect_timeout
            )
        except (OSError, TimeoutError) as err:
            raise AvmConnectionError(
                f"Cannot connect to {self.host}:{self.port}"
            ) from err
        self._writer = writer
        self._reader_task = asyncio.create_task(self._read(reader))

    async def _disconnect(self) -> None:
        task, self._reader_task = self._reader_task, None
        if task and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._drop_connection()

    def _drop_connection(self) -> None:
        writer, self._writer = self._writer, None
        if writer is None:
            return
        writer.close()
        waiters, self._waiters = self._waiters, []
        for _, _, future in waiters:
            if not future.done():
                future.set_exception(AvmConnectionError("Connection lost"))
        self._refresh_now.set()
        self._notify()

    async def _run(self) -> None:
        delay = 1.0
        last_refresh = time.monotonic()
        while True:
            try:
                if not self.connected:
                    await self._disconnect()
                    await self._connect()
                    await self.refresh(full=True)
                    last_refresh = time.monotonic()
                    _LOGGER.info("Reconnected to %s", self.host)
                    self._notify()
                    delay = 1.0
                self._refresh_now.clear()
                try:
                    await asyncio.wait_for(
                        self._refresh_now.wait(), self._heartbeat_interval
                    )
                    triggered = True
                except TimeoutError:
                    triggered = False
                if not self.connected:
                    continue
                if triggered:
                    await asyncio.sleep(self.settle_delay)
                    await self.refresh()
                    again, self._settle_again = self._settle_again, False
                    if again and self.connected:
                        await asyncio.sleep(self.settle_again_delay)
                        await self.refresh()
                    last_refresh = time.monotonic()
                elif time.monotonic() - last_refresh >= self._refresh_period():
                    await self.refresh()
                    last_refresh = time.monotonic()
                else:
                    await self._heartbeat()
            except AvmError as err:
                _LOGGER.debug("Connection problem with %s: %s", self.host, err)
                self._drop_connection()
                await asyncio.sleep(delay)
                delay = min(delay * 2, MAX_RECONNECT_DELAY)

    def _refresh_period(self) -> float:
        if self.state.get("GCTXS", "1") == "1":
            return self._refresh_interval
        return min(self._refresh_interval, REFRESH_INTERVAL_NO_PUSH)

    async def _heartbeat(self) -> None:
        """A tiny query, to notice a connection that has silently died."""
        async with self._command_lock:
            await self._read_batch("IDM", ("IDM?",))

    # -- I/O -----------------------------------------------------------

    async def _read(self, reader: asyncio.StreamReader) -> None:
        buffer = b""
        try:
            while data := await reader.read(4096):
                buffer += data
                *messages, buffer = buffer.split(b";")
                changed = False
                for raw in messages:
                    try:
                        changed |= self._handle(raw.decode("utf-8", "replace").strip())
                    except Exception:  # noqa: BLE001 - keep reading
                        _LOGGER.exception("Could not handle %r", raw)
                if changed:
                    self._notify()
        except OSError as err:
            _LOGGER.debug("Read error: %s", err)
        self._drop_connection()

    def _handle(self, message: str) -> bool:
        """Process one message. Return True if the state changed."""
        if not message:
            return False
        if message[:2] in _ERROR_REASONS:
            self._resolve_error(message[:2], message[2:])
            return False
        parsed = parse_message(message)
        if parsed is None:
            _LOGGER.debug("Ignoring message %r", message)
            return False
        key, value = parsed
        old = self.state.get(key)
        self.state[key] = value
        for waiter in list(self._waiters):
            wanted, _, future = waiter
            if wanted == key:
                self._waiters.remove(waiter)
                if not future.done():
                    future.set_result(value)
        if old == value:
            return False
        if old is not None and key in ("Z1POW", "Z2POW", "Z1INP", "ICN"):
            if key in ("Z1POW", "Z2POW"):
                self._settle_again = True
            self._refresh_now.set()
        return True

    def _resolve_error(self, code: str, echoed: str) -> None:
        reason = _ERROR_REASONS[code]
        for waiter in list(self._waiters):
            _, command, future = waiter
            if command is not None and echoed == command:
                self._waiters.remove(waiter)
                if not future.done():
                    future.set_exception(
                        AvmCommandError(f"Command {echoed!r} {reason}")
                    )
                return
        # Queries for features that are unavailable right now land here.
        _LOGGER.debug("Receiver replied %s to %r", code, echoed)

    async def _send(self, *commands: str) -> None:
        if self._writer is None:
            raise AvmConnectionError("Not connected")
        try:
            self._writer.write("".join(f"{c};" for c in commands).encode())
            await asyncio.wait_for(self._writer.drain(), self._timeout)
        except (OSError, TimeoutError) as err:
            self._drop_connection()
            raise AvmConnectionError("Send failed") from err

    async def _request(
        self, key: str, commands: tuple[str, ...], command: str | None = None
    ) -> str:
        """Send commands and wait for the next value of key."""
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        waiter = (key, command, future)
        self._waiters.append(waiter)
        try:
            await self._send(*commands)
            return await asyncio.wait_for(future, self._timeout)
        except TimeoutError as err:
            raise AvmConnectionError(f"No reply for {key}") from err
        finally:
            with contextlib.suppress(ValueError):
                self._waiters.remove(waiter)
            if future.done() and not future.cancelled():
                future.exception()  # mark as retrieved

    async def query(self, key: str) -> str:
        return await self._request(key, (f"{key}?",))

    async def refresh(self, *, full: bool = False) -> None:
        """Query the receiver. A full refresh also reloads names and identity."""
        async with self._command_lock:
            if full:
                # ICN is asked last, so its reply means the whole batch has arrived.
                await self._read_batch("ICN", tuple(f"{k}?" for k in _STATIC_KEYS))
            else:
                # Inputs can be added or removed, so check the count every time.
                await self._read_batch("ICN", ("ICN?",))
            keys = [*_GLOBAL_KEYS]
            keys += [f"Z{zone}{key}" for zone in ZONES for key in _ZONE_KEYS]
            keys += [f"Z1{key}" for key in _MAIN_ONLY_KEYS]
            inputs = min(self.get_int("ICN") or 0, MAX_INPUTS)
            keys += [
                f"IS{n}{key}" for n in range(1, inputs + 1) for key in _INPUT_KEYS
            ]
            # IDM is always answered, so its reply marks the end of the batch.
            await self._read_batch("IDM", (*(f"{k}?" for k in keys), "IDM?"))

    async def _read_batch(self, key: str, queries: tuple[str, ...]) -> None:
        """Send queries, asking once more if the closing reply goes missing."""
        try:
            await self._request(key, queries)
        except AvmConnectionError:
            if not self.connected:
                raise
            _LOGGER.debug("No reply from %s, asking again", self.host)
            await self._request(key, queries)

    async def set(self, key: str, value: int | str) -> None:
        """Change a setting and wait for the receiver to report it back."""
        command = f"{key}{value}"
        if ";" in command:
            raise AvmCommandError("Commands cannot contain ';'")
        async with self._command_lock:
            await self._request(key, (command, f"{key}?"), command)

    async def press(self, name: str) -> None:
        """Simulate a button on the infrared remote."""
        try:
            code = REMOTE_KEYS[name.lower()]
        except KeyError as err:
            raise AvmCommandError(f"Unknown remote key {name!r}") from err
        command = f"Z1SIM{code}"
        async with self._command_lock:
            # There is no reply to a key press; the trailing query lets a
            # rejection arrive before we return.
            future: asyncio.Future = asyncio.get_running_loop().create_future()
            waiter = ("", command, future)
            self._waiters.append(waiter)
            try:
                await self._request("IDM", (command, "IDM?"))
                if future.done():
                    future.result()
            finally:
                if future.done() and not future.cancelled():
                    future.exception()  # mark as retrieved
                with contextlib.suppress(ValueError):
                    self._waiters.remove(waiter)
