from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import run_cli, synthetic_ifr
from ifr_find import find, load_ifr, main as ifr_main


class IfrParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "setup.ifr.txt"
        self.path.write_text(synthetic_ifr(), encoding="utf-8")
        _, self.stores, self.settings = load_ifr(self.path)

    def test_varstore_mapping(self) -> None:
        self.assertIn(0x2, self.stores)
        self.assertIn(0x7, self.stores)
        self.assertEqual(self.stores[0x2].name, "TestSetup")
        self.assertEqual(self.stores[0x2].guid.__str__(), "11111111-2222-3333-4444-555555555555")
        self.assertEqual(self.stores[0x7].name, "OtherSetup")

    def test_primary_display_is_parsed_with_options(self) -> None:
        matches = find(self.settings, self.stores, ["Primary Display"], exact=True)
        self.assertEqual(len(matches), 1)
        setting = matches[0].setting
        self.assertEqual(setting.kind, "OneOf")
        self.assertEqual(setting.var_store_id, 0x2)
        self.assertEqual(setting.var_offset, 0xBA)
        self.assertEqual(setting.bits, 8)
        self.assertEqual(setting.options, (("Auto", 3), ("PEG Slot", 1)))
        self.assertEqual(matches[0].var_store_name, "TestSetup")

    def test_multiline_help_field_is_parsed(self) -> None:
        matches = find(self.settings, self.stores, ["Multi-line Test"], exact=True)
        self.assertEqual(len(matches), 1)
        setting = matches[0].setting
        self.assertEqual(setting.var_offset, 0x30)
        self.assertEqual(setting.bits, 16)
        self.assertEqual(setting.options, (("Zero", 0), ("One", 1)))

    def test_other_varstore_is_resolved(self) -> None:
        matches = find(self.settings, self.stores, ["Other Setting"], exact=True)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].setting.var_offset, 0x4)
        self.assertEqual(matches[0].var_store.guid.__str__(), "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")

    def test_substring_search_is_case_insensitive(self) -> None:
        matches = find(self.settings, self.stores, ["display"])
        self.assertEqual(len(matches), 1)

    def test_exact_search_does_not_match_substring(self) -> None:
        matches = find(self.settings, self.stores, ["Display"], exact=True)
        self.assertEqual(matches, [])

    def test_no_matches(self) -> None:
        code, stdout, stderr = run_cli(ifr_main, [str(self.path), "NoSuchField"])
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("no matching fields", stderr)

    def test_cli_output(self) -> None:
        code, stdout, stderr = run_cli(
            ifr_main, [str(self.path), "Primary Display", "Other Setting"]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("Primary Display", stdout)
        self.assertIn("TestSetup", stdout)
        self.assertIn("HII VarOffset: 0xba", stdout)
        self.assertIn("PEG Slot = 1", stdout)
        self.assertIn("Other Setting", stdout)

    def test_json_output(self) -> None:
        code, stdout, stderr = run_cli(
            ifr_main, [str(self.path), "Primary Display", "--json"]
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(len(payload["matches"]), 1)
        match = payload["matches"][0]
        self.assertEqual(match["prompt"], "Primary Display")
        self.assertEqual(match["var_offset"], 0xBA)
        self.assertEqual(match["options"][0]["name"], "Auto")

    def test_varstore_listing(self) -> None:
        code, stdout, stderr = run_cli(ifr_main, [str(self.path), "--varstores"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("TestSetup", stdout)
        self.assertIn("OtherSetup", stdout)


if __name__ == "__main__":
    unittest.main()
