import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from cytation5_analyzer import analyze_upload, build_heatmap, summarize_kinetics
from cytation5_analyzer import web_bridge


AMPLIFICATION = b"""# Instrument Type: QuantStudio
# Block Type: 384-Well Block
"Well","Well Position","Cycle Number","Target","Rn","dRn","Sample","Omit"
1,A01,2,Green,14,-2,sample,FALSE
1,A01,1,Green,10,-8,sample,FALSE
2,A2,1,Green,20,-6,sample,FALSE
2,A2,2,Green,30,-3,sample,FALSE
1,A01,1,Red,100,,sample,FALSE
1,A01,3,Red,180,5,sample,FALSE
2,A2,1,Red,900,900,sample,TRUE
25,B1,1,Red,50,,extra,FALSE
"""
PLATE_MAP = b"well,target,crRNA\nA1,sample,guide\nA2,sample,guide\n"


class ChannelTests(unittest.TestCase):
    def test_import_reports_signal_specific_wells_and_cycles(self):
        session = analyze_upload(AMPLIFICATION, "data.csv", PLATE_MAP, "map.csv")
        self.assertEqual(session["axis_kind"], "cycle")
        self.assertEqual(session["channels"], ["Green", "Red"])
        self.assertEqual(session["signals"], ["Rn", "dRn"])
        self.assertEqual(session["timepoints"], [1, 2])
        self.assertEqual(session["timepoints_by_channel"]["Red"], {"Rn": [1, 3], "dRn": [3]})
        self.assertEqual(session["wells_by_channel"]["Red"], {"Rn": ["A1", "B1"], "dRn": ["A1"]})
        self.assertEqual(session["report"]["plate_format"], 384)
        self.assertEqual(session["report"]["unmapped_raw_wells"], ["B1"])
        self.assertFalse(session["mapping"][-1]["include"])

    def test_signal_and_channel_selected_before_baseline_and_aggregation(self):
        session = analyze_upload(AMPLIFICATION, "data.csv", PLATE_MAP, "map.csv")
        args = (session["observations"], session["mapping"])
        kinetics = summarize_kinetics(*args, signal="dRn", baseline=True)
        rows = list(csv.DictReader(io.StringIO(kinetics["csv"])))
        self.assertEqual([row["cycle"] for row in rows], ["1", "2"])
        self.assertEqual([row["n"] for row in rows], ["2", "2"])
        self.assertEqual([float(row["mean"]) for row in rows], [0, 4.5])
        red = build_heatmap(*args, 2.9, channel="Red", signal="Rn", baseline=True)
        self.assertEqual(red["selected_time"], 3)
        self.assertEqual(red["matrix"], [[80]])
        self.assertEqual(red["cells"][0][0]["n"], 1)
        green = build_heatmap(*args, 2, channel="Green", signal="dRn")
        self.assertEqual(green["matrix"], [[-2.5]])

    def test_missing_rn_does_not_remove_valid_drn(self):
        data = b"Well Position,Cycle Number,Target,Rn,dRn\nA1,1,Green,,0\n"
        session = analyze_upload(data, "data.csv")
        args = (session["observations"], session["mapping"])
        self.assertEqual(session["signals"], ["dRn"])
        self.assertEqual(build_heatmap(*args, 1)["matrix"], [[0]])
        with self.assertRaisesRegex(ValueError, "No Rn measurements"):
            build_heatmap(*args, 1, signal="Rn")

    def test_conflicting_repeated_measurement_raises(self):
        with self.assertRaisesRegex(ValueError, "Repeated amplification measurement"):
            analyze_upload(AMPLIFICATION + b"1,A1,1,Green,999,-1,sample,FALSE\n", "data.csv")

    def test_bridge_filters_each_request_without_reloading_file(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp) / "amplification.csv"
            data.write_bytes(AMPLIFICATION)
            loaded = json.loads(web_bridge.load_upload_from_files(str(data), data.name))
        mapping = json.dumps(loaded["mapping"])
        self.assertEqual(loaded["channels"], ["Green", "Red"])
        red = json.loads(web_bridge.heatmap(mapping, '{"channel":"Red","signal":"dRn","time":1}'))
        green = json.loads(web_bridge.heatmap(mapping, '{"channel":"Green","signal":"dRn","time":1}'))
        self.assertEqual(red["matrix"], [[5]])
        self.assertEqual(green["matrix"], [[-8, -6]])
