import csv
import tempfile
import unittest
from pathlib import Path

import station_survey as survey


def row(user, name, t, chip=1, lat=10.0, lon=20.0, frame=None):
    return {"user": user, "site": (name, lat, lon), "t": t, "chip": chip, "frame": frame or (t, name)}


class StationSurveyTest(unittest.TestCase):
    def test_counts_each_station_once_with_unknowns_in_denominator(self):
        rows = [row(1, "a", 0), row(1, "a", 10), row(2, "b", 0, chip=6), row(3, "c", 0, chip=None)]
        result, *_ = survey.summarize(rows, {})
        radio = result["fields"]["radio"]["stations"]
        self.assertEqual(result["stations"], 3)
        self.assertEqual(radio["SX1278"]["n"], 1)
        self.assertEqual(radio["SX1262"]["n"], 1)
        self.assertEqual(radio["unknown"], {"n": 1, "pct": 33.3})

    def test_reception_weighting_is_separate(self):
        rows = [row(1, "a", t) for t in range(9)] + [row(2, "b", 0, chip=6)]
        result, *_ = survey.summarize(rows, {})
        self.assertEqual(result["fields"]["radio"]["stations"]["SX1278"]["pct"], 50.0)
        self.assertEqual(result["reception_weighted"]["radio"]["SX1278"]["pct"], 90.0)

    def test_changed_chip_uses_latest_and_is_flagged(self):
        rows = [row(1, "a", 0, chip=1), row(1, "a", 99, chip=6)]
        result, *_ = survey.summarize(rows, {})
        self.assertEqual(result["fields"]["radio"]["changed"], 1)
        self.assertIn("SX1262", result["fields"]["radio"]["stations"])

    def test_same_account_rename_versus_sibling(self):
        renamed = [row(1, "old", 0), row(1, "new", 5000)]
        siblings = [row(2, "x", 0, frame="f"), row(2, "y", 0, frame="f"), row(2, "x", 10), row(2, "y", 20)]
        far = [row(3, "p", 0), row(3, "q", 5000, lat=40.0)]
        result, *_ = survey.summarize(renamed + siblings + far, {})
        self.assertEqual(result["possible_renames"], 1)
        self.assertEqual(result["stations_if_renames_merged"], 5)
        self.assertEqual(result["same_account_entries"], 6)

    def test_chained_renames_merge_into_one(self):
        rows = [row(1, "a", 0), row(1, "b", 5000), row(1, "c", 9000)]
        result, *_ = survey.summarize(rows, {})
        self.assertEqual(result["possible_renames"], 3)
        self.assertEqual(result["stations_if_renames_merged"], 1)

    def test_move_is_one_station(self):
        result, *_ = survey.summarize([row(1, "a", 0), row(1, "a", 9, lat=11.5)], {})
        self.assertEqual(result["stations"], 1)
        self.assertEqual(result["moved_over_1km"], 1)

    def test_classes_prefer_reception_records_and_keep_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "classes.csv"
            with path.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["station_key", "field", "value", "source", "observed", "dated"])
                w.writerow(["a@1", "antenna_family", "dipole", "s1", "2026-10-07", "reception"])
                w.writerow(["a@1", "antenna_family", "yagi", "s2", "2026-12-20", "profile"])
            classes = survey.load_classes(path)
        rows = [row(1, "a", 0), row(2, "b", 0)]
        result, *_ = survey.summarize(rows, classes)
        family = result["fields"]["antenna_family"]
        self.assertEqual(family["stations"]["dipole"]["n"], 1)
        self.assertEqual(family["stations"]["unknown"]["n"], 1)
        self.assertEqual(family["changed"], 1)
        self.assertEqual(result["combinations"]["radio+antenna_family"]["SX1278 + dipole"]["n"], 1)

    def test_classes_for_unsampled_stations_are_refused(self):
        classes = {("zz@9", "lna"): [{"value": "yes", "dated": "profile", "observed": "2026-12-20"}]}
        with self.assertRaises(ValueError):
            survey.summarize([row(1, "a", 0)], classes)

    def test_user_id_types_do_not_split_an_account(self):
        result, *_ = survey.summarize([row(1, "a", 0), row("1", "b", 0, frame="f2")], {})
        self.assertEqual(result["accounts"], 1)

    def test_classes_reject_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "classes.csv"
            path.write_text("station_key,field,value,source,observed,dated\na@1,lna,none,,2026-12-20,profile\n")
            with self.assertRaises(ValueError):
                survey.load_classes(path)


if __name__ == "__main__":
    unittest.main()
