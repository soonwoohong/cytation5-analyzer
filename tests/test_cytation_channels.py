import unittest

from cytation5_analyzer.core import _parse_cytation_sheets, parse_cytation


class CytationChannelTests(unittest.TestCase):
    def test_unnamed_disjoint_blocks_and_sheets_share_a_channel(self):
        one = [["Time", "A1"], ["00:00:00", 10], ["Time", "E1"], ["00:00:00", 20]]
        two = [["Time", "I1"], ["00:00:00", 30]]
        observations, _ = _parse_cytation_sheets(
            [{"name": "Plate 1", "rows": one}, {"name": "Plate 2", "rows": two}],
            "instrument.xlsx",
        )
        self.assertEqual({row["channel"] for row in observations}, {"Fluorescence"})
        self.assertEqual([row["well"] for row in observations], ["A1", "E1", "I1"])

    def test_disjoint_gen5_blocks_share_a_channel(self):
        rows = [
            ["Time", "T° FAM:485,528", "A1"],
            ["00:00:00", 37, 10],
            ["Time", "T° FAM:485,528", "E1"],
            ["00:00:00", 37, 20],
            ["Time", "T° HEX:535,556", "A1"],
            ["00:00:00", 37, 10],
        ]
        observations, report = _parse_cytation_sheets(
            [{"name": name, "rows": rows} for name in ("Plate 1", "Plate 1 (1)")],
            "instrument.xlsx",
        )
        self.assertEqual(report["duplicate_sheets_skipped"], ["Plate 1 (1)"])
        self.assertEqual(
            [(row["channel"], row["well"]) for row in observations],
            [("FAM:485,528", "A1"), ("FAM:485,528", "E1"), ("HEX:535,556", "A1")],
        )

    def test_sheet_names_and_titles_preserve_equal_valued_channels(self):
        rows = [["Time", "A1"], ["00:00:00", 10]]
        observations, report = _parse_cytation_sheets(
            [{"name": name, "rows": rows} for name in ("FAM", "HEX", "HEX (2)")],
            "instrument.xlsx",
        )
        self.assertEqual([row["channel"] for row in observations], ["FAM", "HEX"])
        self.assertEqual(report["duplicate_sheets_skipped"], ["HEX (2)"])
        csv = b"Channel: Blue\nTime,A1\n00:00:00,10\nRed\nTime,A1\n00:00:00,10\n"
        observations, _ = parse_cytation(csv, "instrument.csv")
        self.assertEqual([row["channel"] for row in observations], ["Blue", "Red"])

    def test_overlapping_blocks_stay_separate_without_distinct_channel_names(self):
        for heading in ("", "T° FAM,"):
            block = f"Time,{heading}A1\n00:00:00," + ("37," if heading else "")
            csv = f"{block}10\n{block}20\n".encode()
            observations, report = parse_cytation(csv, "instrument.csv")
            self.assertEqual(report["blocks_found"], 2)
            self.assertEqual(len({row["channel"] for row in observations}), 2)
