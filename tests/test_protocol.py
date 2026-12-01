"""Protocol tests. Run from the project root: python3 -m unittest discover tests"""

import asyncio
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fake_avm import FakeAvm  # noqa: E402

# Load protocol.py by itself, so Home Assistant is not needed.
spec = importlib.util.spec_from_file_location(
    "protocol", ROOT / "custom_components/anthem_avm/protocol.py"
)
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)


class ParseTests(unittest.TestCase):
    def test_keys_that_end_in_digits(self):
        for message, expected in {
            "Z1VOL-48.0": ("Z1VOL", "-48.0"),
            "Z1PVOL13": ("Z1PVOL", "13"),
            "Z1TON0-0.5": ("Z1TON0", "-0.5"),
            "Z1LEV10.0": ("Z1LEV1", "0.0"),
            "IS1INAppleTV": ("IS1IN", "AppleTV"),
            "IS12ARC1": ("IS12ARC", "1"),
            "GCZ2MMV-40.0": ("GCZ2MMV", "-40.0"),
        }.items():
            self.assertEqual(protocol.parse_message(message), expected, message)

    def test_unknown(self):
        self.assertIsNone(protocol.parse_message("NOPE1"))

    def test_remote_codes_match_web_page_order(self):
        keys = protocol.REMOTE_KEYS
        self.assertEqual(
            (keys["power_on"], keys["setup"], keys["volume_up"], keys["preset"]),
            (10, 12, 25, 36),
        )


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.avm = FakeAvm()
        await self.avm.start()
        self.client = protocol.AvmClient("127.0.0.1", self.avm.port, timeout=1)
        await self.client.start()

    async def asyncTearDown(self):
        await self.client.stop()
        await self.avm.stop()

    async def until(self, condition):
        async with asyncio.timeout(8):
            while not condition():
                await asyncio.sleep(0.02)

    async def test_initial_state(self):
        self.assertEqual(self.client.state["IDM"], "AVM 70")
        self.assertEqual(self.client.inputs()[3], "Steam Machine")
        self.assertEqual(self.client.get_float("Z1VOL"), -48.0)
        self.assertTrue(self.client.is_on(1))
        self.assertFalse(self.client.is_on(2))

    async def test_startup_only_sends_queries(self):
        self.assertTrue(all(c.endswith("?") for c in self.avm.received))

    async def test_set(self):
        await self.client.set("Z1INP", 2)
        self.assertEqual(self.client.state["Z1INP"], "2")
        self.assertIn("Z1INP2", self.avm.received)

    async def test_rejected_command(self):
        with self.assertRaises(protocol.AvmCommandError):
            await self.client.set("Z1ALM", 99)
        with self.assertRaises(protocol.AvmCommandError):
            await self.client.set("Z2VOL", "-50.0")

    async def test_no_command_injection(self):
        with self.assertRaises(protocol.AvmCommandError):
            await self.client.set("Z1INP", "1;Z1POW0")
        self.assertNotIn("Z1POW0", self.avm.received)

    async def test_key_press(self):
        await self.client.press("volume_up")
        self.assertIn("Z1SIM25", self.avm.received)
        with self.assertRaises(protocol.AvmCommandError):
            await self.client.press("self_destruct")

    async def test_push_update_notifies(self):
        calls = []
        self.client.add_listener(lambda: calls.append(1))
        await self.avm.push("Z1VOL-30.5;")
        await self.until(lambda: self.client.state["Z1VOL"] == "-30.5")
        self.assertTrue(calls)

    async def test_one_lost_reply_is_retried(self):
        self.avm.drop = ["IDM?"]
        await self.client.refresh()
        self.assertEqual(self.avm.drop, [])
        self.assertTrue(self.client.connected)

    async def test_two_lost_replies_fail(self):
        self.avm.drop = ["IDM?", "IDM?"]
        with self.assertRaises(protocol.AvmConnectionError):
            await self.client.refresh()

    async def test_select_input_in_each_zone(self):
        await self.client.set("Z1INP", 5)
        await self.avm.push("Z2POW1;")
        self.avm.values["Z2POW"] = "1"
        await self.client.set("Z2INP", 3)
        self.assertEqual(self.client.state["Z1INP"], "5")
        self.assertEqual(self.client.state["Z2INP"], "3")

    async def test_added_input_appears_without_reload(self):
        self.avm.values.update(
            {"ICN": "6", "IS6IN": "New Box", "IS6ARC": "1", "IS6DV": "0", "IS6LS": "0"}
        )
        self.avm.values["IS1IN"] = "Renamed"
        await self.client.refresh()
        self.assertEqual(self.client.inputs()[6], "New Box")
        self.assertEqual(self.client.inputs()[1], "Renamed")

    async def test_removed_input_disappears(self):
        self.avm.values["ICN"] = "4"
        await self.client.refresh()
        self.assertEqual(list(self.client.inputs()), [1, 2, 3, 4])

    async def test_duplicate_input_names(self):
        await self.avm.push("IS2INAppleTV;")
        await self.until(lambda: self.client.state["IS2IN"] == "AppleTV")
        self.assertEqual(self.client.inputs()[2], "AppleTV (2)")

    async def test_reconnects(self):
        port = self.avm.port
        await self.avm.stop()
        await self.until(lambda: not self.client.connected)
        with self.assertRaises(protocol.AvmConnectionError):
            await self.client.set("Z1MUT", 1)
        self.avm.values["Z1VOL"] = "-20.0"
        await self.avm.start(port)
        await self.until(
            lambda: self.client.connected and self.client.state["Z1VOL"] == "-20.0"
        )


class SlowReceiverTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_waits_for_all_values(self):
        avm = FakeAvm()
        avm.delay = 0.005
        await avm.start()
        client = protocol.AvmClient("127.0.0.1", avm.port, timeout=3)
        await client.start()
        self.assertEqual(client.state["Z1LEVD"], "0.0")
        self.assertEqual(client.state["IS5LS"], "100")
        await client.stop()
        await avm.stop()


class UnreachableTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_fails_cleanly(self):
        client = protocol.AvmClient("127.0.0.1", 1, timeout=1)
        with self.assertRaises(protocol.AvmConnectionError):
            await client.start()
        self.assertFalse(client.connected)


if __name__ == "__main__":
    unittest.main()
