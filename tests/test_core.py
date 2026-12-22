from __future__ import annotations

import csv
import io
import unittest
import zipfile

from cytation5_analyzer import (
    analyze_upload,
    build_heatmap,
    merge_mapping_text,
    parse_mapping,
    summarize_kinetics,
)


RAW_CSV = b"""Instrument,Cytation5
Time,A1,A2,B1,B2
11:00:00,100,120,200,220
11:05:00,1100,1300,400,440
11:10:00,2100,2300,600,660
"""

FLAT_MAP = b"""well,target,crRNA,replicate
A1,Target 1,Guide 1,1
A2,Target 1,Guide 1,2
B1,Target 2,Guide 1,1
B2,Target 2,Guide 1,2
"""

GRID_MAP = b""",,,1,2
,,column (crRNAs),Guide 1,
,row(targets),96 maps,1,2
A,Target 1,A,"target: Target 1
crRNA: Guide 1","target: Target 1
crRNA: Guide 1"
"""


class CytationCoreTests(unittest.TestCase):
    def test_gen5_tab_delimited_csv_preserves_empty_positions_and_replicates(self) -> None:
        rows = [
            "Software Version\t3.10",
            "Time\t4:39:40 PM",
            "Plate Type\tGreiner 384 Black",
            "Set Temperature\tSetpoint 37°C, Gradient 0 °C",
            "Start Kinetic\tRuntime 0:05:00, Interval 0:05:00, 2 Reads",
            "    Read\tFAM",
            "End Kinetic\t",
            "",
        ]
        for timestamp, a1, b1 in [("0:00:06", "10", "20"), ("0:05:06", "30", "50")]:
            wells = [""] * 384
            wells[0], wells[1], wells[24], wells[-1] = a1, "0", b1, "70"
            rows.append("\t".join([timestamp, "37.0", *wells]))
        raw = "\r\n".join(rows).encode("cp1252")
        # An even byte count must not make a Windows export look like UTF-16.
        if len(raw) % 2:
            raw += b"\n"
        grid = b'384 maps,1\nA,"target: X\ncrRNA: Y"\nB,"target: X\ncrRNA: Y"\n'
        analysis = analyze_upload(raw, "gen5.csv", grid, "map.csv")
        self.assertEqual(analysis["report"]["plate_format"], 384)
        self.assertEqual(analysis["report"]["unmapped_raw_wells"], ["A2", "P24"])
        self.assertEqual(analysis["channels"], ["FAM"])
        self.assertEqual(analysis["timepoints"], [0, 5])
        self.assertEqual(analysis["observations"][0]["time_seconds"], 6)
        args = (analysis["observations"], analysis["mapping"])
        self.assertEqual(build_heatmap(*args, 5)["matrix"], [[40]])
        self.assertEqual(build_heatmap(*args, 5, baseline=True)["matrix"], [[25]])

    def test_gen5_96_well_csv_and_truncated_row(self) -> None:
        metadata = b"Plate Type,96 wells\nRead,Green\nEnd Kinetic,\n"
        values = [b""] * 96
        values[12] = b"42"
        row = b"0:00:00,37," + b",".join(values)
        analysis = analyze_upload(metadata + row, "instrument.csv")
        self.assertEqual(analysis["report"]["plate_format"], 96)
        self.assertEqual(analysis["observations"][0]["well"], "B1")
        with self.assertRaisesRegex(ValueError, "well columns"):
            analyze_upload(metadata + row + b"\n" + row[:-1], "instrument.csv")

    def test_optional_mapping_uses_well_addresses(self) -> None:
        analysis = analyze_upload(RAW_CSV, "raw.csv")

        self.assertEqual(analysis["mapping_mode"], "well addresses")
        self.assertEqual(analysis["report"]["mapped_wells"], 4)
        self.assertEqual(
            [item["target"] for item in analysis["mapping"]],
            ["A1", "A2", "B1", "B2"],
        )
        kinetics = summarize_kinetics(
            analysis["observations"], analysis["mapping"]
        )
        self.assertEqual(len(kinetics["panels"]), 1)
        self.assertEqual(len(kinetics["panels"][0]["series"]), 4)

    def test_flat_mapping_aggregates_replicates(self) -> None:
        analysis = analyze_upload(RAW_CSV, "raw.csv", FLAT_MAP, "map.csv")
        kinetics = summarize_kinetics(
            analysis["observations"], analysis["mapping"]
        )
        first_target = kinetics["panels"][0]["series"][0]

        self.assertEqual(first_target["target"], "Target 1")
        self.assertEqual(first_target["points"][1]["mean"], 1200)
        self.assertEqual(first_target["points"][1]["n"], 2)

        heatmap = build_heatmap(
            analysis["observations"], analysis["mapping"], 5
        )
        self.assertEqual(heatmap["selected_time"], 5)
        self.assertEqual(heatmap["matrix"], [[1200, 420]])

    def test_baseline_subtraction_is_per_well(self) -> None:
        analysis = analyze_upload(RAW_CSV, "raw.csv", FLAT_MAP, "map.csv")
        kinetics = summarize_kinetics(
            analysis["observations"], analysis["mapping"], baseline=True
        )

        first_target = kinetics["panels"][0]["series"][0]
        self.assertEqual(first_target["points"][0]["mean"], 0)
        self.assertEqual(first_target["points"][1]["mean"], 1090)

    def test_grid_mapping_is_recognized(self) -> None:
        mapping = parse_mapping(GRID_MAP, "grid.csv")

        self.assertEqual(len(mapping), 2)
        self.assertEqual(mapping[0]["well"], "A1")
        self.assertEqual(mapping[0]["target"], "Target 1")
        self.assertEqual(mapping[0]["crrna"], "Guide 1")

    def test_manual_orders_preserve_sparse_groups_and_csv_values(self) -> None:
        mapping = b"well,target,crRNA\nA1,X,A\nA2,X,A\nB1,Y,A\nB2,X,B\n"
        analysis = analyze_upload(RAW_CSV, "raw.csv", mapping, "map.csv")
        args = (analysis["observations"], analysis["mapping"])
        order = {"target_order": ["Y", "unknown", "Y"], "crrna_order": ["B"]}

        kinetics = summarize_kinetics(*args, **order)
        self.assertEqual(kinetics["crrna_order"], ["B", "A"])
        self.assertEqual(kinetics["target_order"], ["Y", "X"])
        panels = [
            [series["target"] for series in panel["series"]]
            for panel in kinetics["panels"]
        ]
        self.assertEqual(panels, [["X"], ["Y", "X"]])
        groups = [
            (row["crRNA"], row["target"])
            for row in csv.DictReader(io.StringIO(kinetics["csv"]))
        ]
        self.assertEqual(
            list(dict.fromkeys(groups)), [("B", "X"), ("A", "Y"), ("A", "X")]
        )

        heatmap = build_heatmap(*args, 5, **order)
        self.assertEqual(heatmap["matrix"], [[None, 440], [400, 1200]])
        cells = heatmap["cells"]
        self.assertEqual((cells[1][1]["target"], cells[1][1]["n"]), ("X", 2))
        rows = list(csv.reader(io.StringIO(heatmap["csv"])))
        self.assertEqual(rows[:2], [["crRNA", "Y", "X"], ["B", "", "440.0"]])

    def test_manual_mapping_merge(self) -> None:
        analysis = analyze_upload(RAW_CSV, "raw.csv")
        merged = merge_mapping_text(
            "well,target,crRNA,replicate,include\n"
            "A1,Positive,Guide X,2,true\n"
            "B2,Negative,Guide X,1,false\n",
            analysis["mapping"],
        )

        self.assertEqual(merged[0]["target"], "Positive")
        self.assertEqual(merged[0]["replicate"], 2)
        self.assertFalse(merged[-1]["include"])

    def test_minimal_xlsx_is_read_without_external_packages(self) -> None:
        workbook = _minimal_xlsx()
        analysis = analyze_upload(workbook, "raw.xlsx")

        self.assertEqual(analysis["report"]["wells_found"], 2)
        self.assertEqual(analysis["timepoints"], [0.0, 5.0])


def _minimal_xlsx() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0"?>
            <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
              <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
              <Default Extension="xml" ContentType="application/xml"/>
              <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
              <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
            </Types>""",
        )
        archive.writestr(
            "xl/workbook.xml",
            """<?xml version="1.0"?>
            <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
              xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
              <sheets><sheet name="Plate" sheetId="1" r:id="rId1"/></sheets>
            </workbook>""",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """<?xml version="1.0"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
              <Relationship Id="rId1"
                Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
                Target="worksheets/sheet1.xml"/>
            </Relationships>""",
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            """<?xml version="1.0"?>
            <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
              <sheetData>
                <row r="1">
                  <c r="A1" t="inlineStr"><is><t>Time</t></is></c>
                  <c r="B1" t="inlineStr"><is><t>A1</t></is></c>
                  <c r="C1" t="inlineStr"><is><t>A2</t></is></c>
                </row>
                <row r="2"><c r="A2"><v>0.5</v></c><c r="B2"><v>100</v></c><c r="C2"><v>120</v></c></row>
                <row r="3"><c r="A3"><v>0.5034722222</v></c><c r="B3"><v>200</v></c><c r="C3"><v>240</v></c></row>
              </sheetData>
            </worksheet>""",
        )
    return output.getvalue()


if __name__ == "__main__":
    unittest.main()
