"""A stand-in receiver, seeded with replies captured from a real AVM 70."""

import asyncio

REPLIES = {
    "IDM": "AVM 70", "IDS": "HD.80/00.04", "EMAC": "020000000001", "GSN": "TEST0001",
    "GCDN": "AVM 70-TEST", "GCTXS": "1", "ICN": "5", "GCFPB": "0", "GCMMV": "-7.0", "GCZ2MMV": "-40.0",
    "Z1POW": "1", "Z1VOL": "-48.0", "Z1PVOL": "13", "Z1MUT": "0", "Z1INP": "1",
    "Z2POW": "0", "Z2VOL": "-45.0", "Z2PVOL": "15", "Z2MUT": "0", "Z2INP": "1",
    "Z1ALM": "3", "Z1BAL": "0.0", "Z1TON0": "0.0", "Z1TON1": "0.0",
    "Z1AIN": "No Signal", "Z1AIR": "lossy input formats", "Z1SRT": "48",
    "Z1IRH": "3840", "Z1IRV": "2160",
    **{f"Z1LEV{c}": "0.0" for c in "156789ABCD"},
}
for n, name in enumerate(("AppleTV", "PS5", "Steam Machine", "Nintendo Switch", "Zidoo"), 1):
    REPLIES.update({f"IS{n}IN": name, f"IS{n}ARC": "1", f"IS{n}DV": "0", f"IS{n}LS": "100"})


class FakeAvm:
    def __init__(self):
        self.values = dict(REPLIES)
        self.received = []
        self.writers = []
        self.delay = 0
        self.drop = []  # commands to ignore, one time each
        self.server = None
        self.port = 0

    async def start(self, port=0):
        self.server = await asyncio.start_server(self._client, "127.0.0.1", port)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self):
        self.server.close()
        for writer in self.writers:
            writer.close()
        await self.server.wait_closed()
        self.writers.clear()

    async def push(self, text):
        for writer in self.writers:
            writer.write(text.encode())
            await writer.drain()

    async def _client(self, reader, writer):
        self.writers.append(writer)
        buffer = b""
        try:
            while data := await reader.read(4096):
                *commands, buffer = (buffer + data).split(b";")
                for raw in commands:
                    if raw.decode() in self.drop:
                        self.drop.remove(raw.decode())
                        continue
                    reply = self._reply(raw.decode())
                    if self.delay:
                        await asyncio.sleep(self.delay)
                    if reply:
                        # Split writes to exercise reassembly in the client.
                        payload = f"{reply};".encode()
                        writer.write(payload[:3])
                        writer.write(payload[3:])
                await writer.drain()
        except OSError:
            pass

    def _reply(self, command):
        self.received.append(command)
        if command.endswith("?"):
            key = command[:-1]
            return key + self.values[key] if key in self.values else f"!I{command}"
        if command.startswith("Z1SIM"):
            return None
        for key in sorted(self.values, key=len, reverse=True):
            if command.startswith(key):
                value = command[len(key):]
                if key == "Z1ALM" and not 0 <= int(value) <= 8:
                    return f"!R{command}"
                if key.startswith("Z2") and key != "Z2POW" and self.values["Z2POW"] == "0":
                    return f"!Z{command}"
                self.values[key] = value
                return None
        return f"!I{command}"
