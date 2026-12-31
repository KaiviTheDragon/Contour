"""Discord Rich Presence over the local pipe of the Discord client.

Everything that may wait for Discord happens in a background thread, so the
pen is never delayed. Closing the pipe removes the status from the profile.
"""

import json
import os
import struct
import threading
import uuid

APP = "1588306070844219394"
PIPES = [rf"\\.\pipe\discord-ipc-{i}" for i in range(10)]
HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
GAP = 5  # Discord accepts five updates in 20 seconds.
RETRY = 15
OFF, SEARCH, READY = "Выключено", "Discord не найден, ищу снова", "Discord подключён"


def pack(op, data):
    body = json.dumps(data).encode()
    return struct.pack("<II", op, len(body)) + body


class Link(threading.Thread):
    """One connection from switching the status on until switching it off."""

    def __init__(self, pipes=PIPES, gap=GAP, retry=RETRY):
        super().__init__(daemon=True, name="discord")
        self.pipes, self.gap, self.retry = pipes, gap, retry
        self.state = SEARCH
        self.wanted = self.sent = None
        self.pipe = None
        self.wake = threading.Event()
        self.over = threading.Event()

    def show(self, activity):
        """Ask for a new status. None hides it."""
        if activity != self.wanted:
            self.wanted = activity
            self.wake.set()

    def stop(self):
        self.over.set()
        self.wake.set()

    def run(self):
        while not self.over.is_set():
            self.wake.clear()
            wanted = self.wanted
            try:
                if self.pipe is None:
                    self.connect()
                if wanted != self.sent:
                    self.send(wanted)
                    self.sent = wanted
                    self.over.wait(self.gap)
                    continue
            except (OSError, ValueError, struct.error):
                self.close()
                self.state = SEARCH
                self.over.wait(self.retry)
                continue
            self.wake.wait()
        self.close()
        self.state = OFF

    def connect(self):
        for path in self.pipes:
            try:
                self.pipe = open(path, "r+b", buffering=0)
                break
            except OSError:
                continue
        else:
            raise OSError("Discord is not running")
        self.pipe.write(pack(HANDSHAKE, {"v": 1, "client_id": APP}))
        self.receive()
        self.state = READY

    def close(self):
        if self.pipe:
            try:
                self.pipe.close()
            except OSError:
                pass
        self.pipe = self.sent = None

    def exactly(self, size):
        data = b""
        while len(data) < size:
            part = self.pipe.read(size - len(data))
            if not part:
                raise OSError("Discord closed the pipe")
            data += part
        return data

    def receive(self, nonce=None):
        """Return the next message, or the answer to the request with this nonce."""
        while True:
            op, size = struct.unpack("<II", self.exactly(8))
            data = json.loads(self.exactly(size))
            if op == CLOSE:
                raise OSError(data.get("message", "Discord refused the connection"))
            if op == PING:
                self.pipe.write(pack(PONG, data))
            elif op == FRAME and (nonce is None or data.get("nonce") == nonce):
                return data

    def send(self, activity):
        nonce = str(uuid.uuid4())
        args = {"pid": os.getpid()}
        if activity:
            args["activity"] = activity
        self.pipe.write(pack(FRAME, {"cmd": "SET_ACTIVITY", "args": args, "nonce": nonce}))
        answer = self.receive(nonce)
        # Repeating a rejected status would not help: wait for the next one.
        failed = answer.get("evt") == "ERROR"
        self.state = f"Discord: {answer['data'].get('message')}" if failed else READY
        return answer
