"""Normal and damaged inputs, export contracts and state boundaries."""

import copy
import csv
import io
import json
import unittest
import zipfile

import numpy as np

from yangsheng.analysis import canonical, demo, inspect, marker_file, run
from yangsheng.data import DataError, molecular, numeric, responses, write_csv
from yangsheng.export import archive, snapshot, tables
from yangsheng.lenses import peptide_table
from yangsheng.transfer import checked

H = "subject,specimen,background,agent,response\n"


def records(n=18):
    return H + "".join(
        f"u{i},r{i},anchor,{k},{(i * j) % 11}\n" for i in range(n) for j, k in enumerate("ABC", 1)
    )


class ImportTests(unittest.TestCase):
    def test_reordered_tsv_bom(self):
        rows = "\ufeffresponse\tspecimen\tagent\tsubject\tbackground\n1\ts\ta\tu\tb\n2\ts\tc\tu\tb\n3\ts\td\tu\tb"
        a = responses(rows)
        self.assertEqual(a.agents, ["a", "c", "d"])
        self.assertEqual(a.rows, 3)

    def test_duplicate_case_header(self):
        self.assertRaises(DataError, responses, records().replace("response", "Response,RESPONSE"))

    def test_duplicate_compound(self):
        self.assertRaises(DataError, responses, records() + "u0,r0,anchor,A,1")

    def test_duplicate_after_normalizing_unicode(self):
        self.assertRaises(DataError, molecular, "specimen,layer,x\né,a,0\ne\u0301,a,3")

    def test_crossed_identifier(self):
        self.assertRaises(DataError, responses, records() + "other,r1,other,Z,7")

    def test_duplicate_case_agent(self):
        self.assertRaises(DataError, responses, records().replace("A,0", "a,0", 1))

    def test_explicit_omissions(self):
        p = responses(records().replace("A,0", "A,NA", 1))
        self.assertEqual(p.missing, 1)
        self.assertEqual(len(p.measures["anchor", "A"]), 17)

    def test_too_few_units(self):
        self.assertRaises(DataError, run, dict(response=records(6)))

    def test_too_few_model_units(self):
        job = dict(response=records(), markers="specimen,layer,G\nr1,x,3\nr2,x,5")
        self.assertRaises(DataError, run, job)

    def test_markers_identity_columns(self):
        for h in ["subject", "outcome", "Email", "treatment", "patientid"]:
            self.assertRaises(DataError, molecular, "specimen,layer," + h + "\ns1,q,1")

    def test_missing_and_zero_support(self):
        self.assertRaises(DataError, marker_file, "specimen,layer,G\nv2,t,0|0")
        m = marker_file("specimen,layer,G\nv2,t,|0\nv3,t,-0.25|4")
        self.assertEqual(m.counts["t"]["v3"][0], 4)
        self.assertTrue(np.isnan(m.layers["t"]["v2"][0]))

    def test_wrong_mapping_peptide(self):
        for g in ["G", "H"]:
            self.assertRaises(
                DataError, peptide_table, "specimen,protein,peptide,value\ns,G,a,2\ns," + g + ",a,1"
            )

    def test_whitespace_missing(self):
        for text in ["", " \n\n\t", 'abc,"', "\0", "a,b,c\nb,c"]:
            self.assertRaises(DataError, responses, text)

    def test_reject_wrong_column_width(self):
        self.assertRaises(DataError, responses, records() + "q,r,1,0")

    def test_numeric_edge_cases(self):
        for s in [
            "1e4000",
            "0x12",
            "2.4.6",
            "-1e-500",
            "1,001",
            "3%",
            "1e35",
            "inf",
            "-Infinity",
            "=4+6",
            "1E+100",
        ]:
            self.assertRaises(DataError, numeric, s, 1)
        for s in ["0e-110", "-1.0", ".5", "+4", "2E+11", "1e-25", "-1e25", "01.0", " 0.25 "]:
            self.assertEqual(numeric(s, 1), float(s))

    def test_spreadsheet_escape(self):
        text = write_csv([["=SUM(A1)", "@name", "-1+4", "+cmd", "-0.123|7", " -2*3", -32.1]])
        row = next(csv.reader(io.StringIO(text)))
        for j in (0, 1, 2, 3, 5):
            self.assertTrue(row[j].startswith("'"))
        self.assertEqual(row[4], "-0.123|7")
        self.assertEqual(row[-1], "-32.1")

    def test_unknown_and_invalid_settings(self):
        for k, v in [
            ("permutations", False),
            ("first", 0),
            ("seed", -1),
            ("cycles", "99"),
            ("mode", "raw"),
            ("repeats", 1),
            ("sign", 0),
            ("coverage", 1.5),
            ("controls", ["A"]),
            ("penalty", np.nan),
            ("fit", "true"),
            ("unknown", "entry"),
            ("agents", ["A", "B", "B"]),
            ("agents", ["A", "B", "C", "D"]),
            ("anchor", {}),
            ("controls", [[1]]),
        ]:
            self.assertRaises(DataError, run, dict(response=records(), settings={k: v}))

    def test_frozen_malformed(self):
        for bad in [
            {},
            {"features": ["X"], "weights": [[1, 1]]},
            {"features": ["X"], "weights": [[1, 1, np.nan]]},
        ]:
            self.assertRaises(DataError, checked, bad)

    def test_frozen_extraneous_fields(self):
        bad = dict(
            axes=["shared", "between", "within"],
            features=["X"],
            weights=[[1, 1, 1]],
            extra="unrecognized",
        )
        self.assertRaises(DataError, checked, bad)

    def test_no_text_credentials_from_settings(self):
        self.assertRaises(
            DataError, inspect, dict(response=records(), settings={"layer": "unrelated input"})
        )

    def test_unknown_on_transfer(self):
        m = dict(axes=["shared", "between", "within"], features=["X"], weights=[[1, 1, 1]])
        self.assertRaises(DataError, inspect, dict(model=m, settings={"agents": ["irrelevant"]}))

    def test_subject_group_case(self):
        self.assertRaises(DataError, molecular, "specimen,layer,X\ns1,Training,2\ns2,training,3")

    def test_reject_infinite_project_values(self):
        self.assertRaises(DataError, run, dict(response=records(), settings={"seed": float("inf")}))


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        job = demo()
        job["settings"].update(repeats=59, cycles=1, permutations=29)
        cls.result = run(job)
        cls.job = job

    def test_identical_project_replay(self):
        v = run(json.loads(json.dumps(self.job)))
        self.assertEqual(v["id"], self.result["id"])
        self.assertEqual(canonical(v), canonical(self.result))
        self.assertEqual(archive(v), archive(self.result))

    def test_aggregate_excludes_units(self):
        with zipfile.ZipFile(io.BytesIO(archive(self.result))) as z:
            alltext = b"".join(z.read(n) for n in z.namelist())
            self.assertNotIn(b"U001", alltext)
            self.assertNotIn(b"E001", alltext)
            self.assertIn("summary.html", z.namelist())
            self.assertIn("frozen.json", z.namelist())
            self.assertNotIn("results.json", z.namelist())
            self.assertIsNone(z.testzip())

    def test_export_column_counts(self):
        for name, content in tables(self.result, True).items():
            rows = list(csv.reader(io.StringIO(content)))
            self.assertTrue(all(len(r) == len(rows[0]) for r in rows), name)

    def test_explicit_private_export(self):
        with zipfile.ZipFile(io.BytesIO(archive(self.result, True))) as z:
            self.assertIn(b"U001", z.read("coordinates.csv"))
            self.assertEqual(json.loads(z.read("results.json")), self.result)

    def test_html_escapes_labels(self):
        r = copy.deepcopy(self.result)
        r["settings"]["agents"][0] = "<b>Text & text</b>"
        page = snapshot(r)
        self.assertIn("&lt;b&gt;Text &amp; text&lt;/b&gt;", page)
        self.assertNotIn("<b>Text & text</b>", page)

    def test_frozen_roundtrip(self):
        result = run(
            dict(model=self.result["frozen"], external=self.job["external"], settings={"repeats": 59})
        )
        self.assertEqual(result["transfer"], self.result["transfer"])

    def test_frozen_roundtrip_nondefault_coverage(self):
        job = copy.deepcopy(self.job)
        job["settings"]["coverage"] = 0.97
        v = run(job)
        reloaded = inspect(dict(model=v["frozen"], external=job["external"]))
        self.assertEqual(reloaded["settings"]["coverage"], 0.97)

    def test_frozen_single_project(self):
        self.assertRaises(DataError, run, dict(model=self.result["frozen"], response=records()))

    def test_different_settings_change_identifier(self):
        cp = copy.deepcopy(self.job)
        cp["settings"].update(seed=1000)
        self.assertNotEqual(run(cp)["id"], self.result["id"])


if __name__ == "__main__":
    unittest.main()
