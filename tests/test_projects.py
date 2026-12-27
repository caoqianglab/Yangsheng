"""End-to-end replay of the document produced by Save project."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yangsheng.__main__ import load_project, main
from yangsheng.analysis import demo, inspect, run
from yangsheng.export import archive


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = demo()
        cls.full["settings"].update(repeats=49, permutations=19, cycles=1, seed=127, coverage=0.61)
        cls.fit = run(cls.full)

    def setUp(self):
        self.r = tempfile.TemporaryDirectory()
        self.addCleanup(self.r.cleanup)
        self.dest = Path(self.r.name)
        self.doc = self.dest / "Saved study.json"
        self.result = self.dest / "Output.zip"

    def save(self, job):
        data = dict(
            format="Yangsheng/1",
            tables={k: v for k, v in job.items() if k != "settings"},
            title="Study Δ",
            example=False,
            settings=inspect(job)["settings"],
        )
        self.doc.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")

    def invoke(self, *args):
        with (
            patch.object(
                sys,
                "argv",
                ["yangsheng", "--project", str(self.doc), "--out", str(self.result), *args],
            ),
            patch("sys.stdout", new_callable=io.StringIO),
            patch("sys.stderr", new_callable=io.StringIO),
        ):
            main()

    def test_saved_training_project_replays_exact_archive(self):
        self.save(self.full)
        self.invoke()
        self.assertEqual(self.result.read_bytes(), archive(self.fit))

    def test_original_tables_and_frozen_score(self):
        job = dict(
            model=self.fit["frozen"], external=self.full["external"], settings=dict(repeats=49)
        )
        self.save(job)
        self.invoke()
        self.assertEqual(self.result.read_bytes(), archive(run(job)))

    def test_legacy_flat_jobs(self):
        self.doc.write_text(json.dumps(self.full), encoding="utf8")
        self.assertEqual(self.full, load_project(self.doc))

    def test_explicit_settings_are_used(self):
        job = {
            "response": self.full["response"],
            "settings": {"fit": False, "mode": "z", "repeats": 49},
        }
        self.save(job)
        settings = self.dest / "Other settings.json"
        overrides = {"mode": "rank", "repeats": 55, "first": True}
        settings.write_text(json.dumps(overrides), encoding="utf8")
        self.invoke("--settings", str(settings))
        self.assertEqual(self.result.read_bytes(), archive(run({**job, "settings": overrides})))
        self.assertEqual(load_project(self.doc)["settings"]["mode"], "z")

    def test_project_without_metadata(self):
        self.doc.write_text(
            json.dumps(
                {
                    "format": "Yangsheng/1",
                    "tables": {"response": self.full["response"], "markers": None, "external": ""},
                }
            ),
            encoding="utf8",
        )
        self.assertEqual(load_project(self.doc), {"response": self.full["response"], "settings": {}})

    def test_malformed_and_ambiguous_inputs(self):
        valid = dict(format="Yangsheng/1", tables=dict(response=self.full["response"]))
        for value in [
            [],
            {},
            "not a project",
            {"tables": {}},
            {**valid, "format": "Yangsheng/2"},
            {**valid, "tables": []},
            {**valid, "settings": []},
            {**valid, "tables": {}},
            {**valid, "response": self.full["response"]},
        ]:
            self.doc.write_text(json.dumps(value), encoding="utf8")
            with self.assertRaises(SystemExit):
                self.invoke()
            self.assertFalse(self.result.exists())

    def test_existing_archive_is_untouched(self):
        self.save(self.full)
        self.result.write_bytes(b"prior document")
        with self.assertRaises(SystemExit):
            self.invoke()
        self.assertEqual(self.result.read_bytes(), b"prior document")


if __name__ == "__main__":
    unittest.main()
