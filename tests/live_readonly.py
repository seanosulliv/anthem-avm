"""Load state from a real receiver. Sends queries only; changes nothing.

Usage: python3 tests/live_readonly.py <host>
"""

import asyncio
import sys

from test_protocol import protocol


async def main(host):
    client = protocol.AvmClient(host)
    sent = []
    send = client._send

    async def only_queries(*commands):
        assert all(c.endswith("?") for c in commands), commands
        sent.extend(commands)
        await send(*commands)

    client._send = only_queries
    await client.start()
    state = client.state
    print(f"{state['IDM']} firmware {state['IDS']}")
    print("inputs:", client.inputs())
    for zone in protocol.ZONES:
        print(f"zone {zone}: on={client.is_on(zone)} volume={state.get(f'Z{zone}VOL')} dB")
    answered = {c[:-1] for c in sent if c[:-1] in state}
    missing = sorted({c[:-1] for c in sent} - answered)
    print(f"{len(answered)} values read; unanswered: {missing or 'none'}")
    await client.stop()


asyncio.run(main(sys.argv[1]))
