import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_search as search


HEADER = "记录键,赛事,日期,项目,分组,所属,姓名,原因\n"
SAMPLE = HEADER + (
    "b,第2回記録会,2026-11-29,5000m,12,甲大,名前甲,\n"
    "a,第2回記録会,2026-11-29,5000m,2組,甲大,名前乙,\n"
    "c,第2回記録会,2026-11-29,5000m,,乙大,名前丙,比赛日待证\n"
    "d,第2回記録会,2026-11-29,10000m,1,乙大,名前丁,\n"
    "e,第2回記録会,2026-11-30,5000m,,,名前戊,\n"
    "f,別大会,2026-11-29,半马,,,名前己,\n"
)


class PerformanceSearchTest(unittest.TestCase):
    def test_grouping_hints_and_privacy(self):
        plan = search.build_plan(io.StringIO(SAMPLE))
        self.assertEqual("search_plan_only", plan["status"])
        self.assertEqual(6, plan["record_count"])
        self.assertEqual(4, len(plan["groups"]))
        group = next(g for g in plan["groups"] if g["date_disputed_keys"])
        self.assertEqual(["c"], group["date_disputed_keys"])
        self.assertEqual("2026-11-29", group["date_hint"])
        self.assertEqual([None, "2", "12"], [h["heat_hint"] for h in group["heats"]])
        self.assertEqual([["c"], ["a"], ["b"]], [h["record_keys"] for h in group["heats"]])
        self.assertIsNone(group["heats"][0]["optional_x"])
        self.assertIn("2組", group["heats"][1]["optional_x"])
        self.assertEqual(2, len(group["teams"]))
        text = json.dumps(plan, ensure_ascii=False)
        self.assertNotIn("名前", text)
        self.assertNotIn("from:", text)
        self.assertIn("ハーフマラソン", text)

    def test_account_scope_and_search_windows(self):
        for account, scope in [("Example", []), ("Example", ["第2回"]), (None, ["別大会"]),
                               ("foo OR bar", ["別大会"])]:
            with self.assertRaises(ValueError):
                search.build_plan(io.StringIO(SAMPLE), account, scope)
        plan = search.build_plan(io.StringIO(SAMPLE), "@Example", ["第2回記録会"])
        for group in plan["groups"]:
            if group["meet"] == "別大会":
                self.assertNotIn("Example", json.dumps(group))
                continue
            queries = group["organizer"]
            self.assertIn("from:Example filter:images", queries["images_x"])
            self.assertIn("完走", queries["results_x"])
            self.assertIn("訂正", queries["corrections_x"])
            self.assertNotIn("until:", queries["corrections_x"])
            self.assertIn("site:x.com/Example", queries["results_web"])
            if group["date_hint"] == "2026-11-29":
                self.assertIn("since:2026-11-28 until:2026-12-07", queries["images_x"])

    def test_invalid_dates_duplicate_keys_and_missing_fields(self):
        for data in ["日期\n", HEADER, SAMPLE.replace("b,", "a,", 1),
                     SAMPLE.replace("11-29", "11-31"), SAMPLE.replace("11-29", "11-29T10:00")]:
            with self.assertRaises(ValueError):
                search.build_plan(io.StringIO(data))

    def test_cli_create_only_and_bom(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(io.StringIO()):
            src, out = Path(folder) / "held.csv", Path(folder) / "private.json"
            src.write_text(HEADER + "k,記録会,2026-03-01,5000m,,,,\n", encoding="utf-8-sig")
            args = ["--input", str(src), "--output", str(out), "--account", "Example"]
            search.main(args)
            original = out.read_bytes()
            self.assertEqual("Example", json.loads(original)["groups"][0]["account_hint"])
            for target in (out, out.with_suffix(".csv"), Path(__file__).with_suffix(".json")):
                with self.assertRaises(SystemExit):
                    search.main(["--input", str(src), "--output", str(target)])
            self.assertEqual(original, out.read_bytes())


if __name__ == "__main__":
    unittest.main()
