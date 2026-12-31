"""Invariants for the reviewed cross-season collection. No private files required."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(ROOT))
import performance_documents as docs
import rescan_athletics as federation


class Partitions(unittest.TestCase):
    def test_approved_partitions_and_affiliations(self):
        for name, size, digest in (
            ("partitions", 482, "ada2281fe7db48c7fe5dd76a5ae36efd2c47a59918de42fd445370f1e6bfdf9e"),
            ("affiliations", 4, "aa6513e4f2f37f2ee5d965dbf03b78b1e8bf54799660e7ce56cab397a17b39e6"),
        ):
            data = json.loads((ROOT / f"rescan-{name}.json").read_bytes(),
                              object_pairs_hook=docs.unique_object)
            if name == "partitions":
                legacy, season, followup = data[:size], data[size:size+125], data[size+125:size+171]
                season2122 = data[size+171:926]
                season2020 = data[927:994]
                rescan2020 = data[994:1039]
                recovered = data[1039:]
                self.assertEqual(len(recovered), 9)
                self.assertTrue(all(row["date"].startswith("2020-") for row in recovered))
                self.assertEqual(hashlib.sha256(json.dumps(recovered, sort_keys=True).encode()).hexdigest(),
                                 "1e322553ba2d6744ad0e0e5695e8963a9d749809a6b34c63a5cbe61e89eb68f9")
                self.assertEqual(len(rescan2020), 45)
                self.assertTrue(all(row["date"].startswith("2020-") for row in rescan2020))
                self.assertEqual(hashlib.sha256(json.dumps(rescan2020, sort_keys=True).encode()).hexdigest(),
                                 "1df17b8cb2fd46f91ac5bfd5129710770a501fdd16538e5ffa237e6b45d6c1a4")
                self.assertEqual(len(season2020), 67)
                self.assertTrue(all(row["date"].startswith("2020-") for row in season2020))
                self.assertEqual(hashlib.sha256(json.dumps(season2020, sort_keys=True).encode()).hexdigest(),
                                 "ed2340c7251025c380ad1af11a3166a312e0a283bc8409101f1b7046e8c413d1")
                priority = data[926:927]
                self.assertEqual(len(priority), 1)
                self.assertTrue(all(row["date"][:4] in ("2021", "2022") for row in priority))
                self.assertEqual(hashlib.sha256(json.dumps(priority, sort_keys=True).encode()).hexdigest(),
                                 "6fada246944dd1096ea99e85056a5adfe0a0fa6dd1ad708d04d4431291176a91")
                self.assertEqual(len(season2122), 273)
                self.assertTrue(all(x["date"][:4] in ("2021", "2022") for x in season2122))
                self.assertEqual(hashlib.sha256(json.dumps(season2122, sort_keys=True).encode()).hexdigest(),
                                 "3dec1488d8264aed5af1e6523386b5362c3bbf5383db42732b1ddbde88aabc9e")
                self.assertEqual(len(followup), 46)
                self.assertTrue(all(x["date"].startswith("2023-") and x["event"] in ("5000m", "10000m")
                                    for x in followup))
                self.assertEqual(hashlib.sha256(json.dumps(followup, sort_keys=True).encode()).hexdigest(),
                                 "ceb822a9ae7ad7434525499b6540f08f74d3f092b1c09ca02f5f21d8188438e1")
                self.assertEqual(len(season), 125)
                self.assertTrue(all(x["date"].startswith("2023-") for x in season))
                self.assertEqual(hashlib.sha256(json.dumps(season, sort_keys=True).encode()).hexdigest(),
                                 "178e32859a733d17d4d6f158ec581787c8d9148c921e831fbec8618977b87e3d")
                self.assertTrue(all("path" not in x for x in data))
                self.assertEqual(len(data), len({json.dumps(x, sort_keys=True) for x in data}))
            else:
                legacy = data
            self.assertEqual(len(legacy), size)
            self.assertEqual(hashlib.sha256(json.dumps(legacy, sort_keys=True).encode()).hexdigest(),
                             digest)

    def test_federation_requires_exact_identity_heat_and_finish(self):
        sample = dict(athlete=dict(firstName="Taro", lastName="EXAMPLE", id=100),
                      result="28:00.00", rank="2")
        heat = dict(id="group-0-discipline-0-race-0", heatNumber="3", rows=[sample])
        finish = dict(international="Taro EXAMPLE", name="例 太郎", university="例大学",
                      mark="28:00.00", id=100)
        entry = dict(url="https://example.org/1", event="10000m", sha256="a" * 64)
        proof = dict(entry, finishers={"3-2": finish})
        with patch.object(Path, "read_bytes", return_value=json.dumps({entry["sha256"]: proof}).encode()):
            def extract(race):
                data = json.dumps([race], separators=(",", ":")).encode()
                return list(federation.parse(data, entry))
            row, = extract(heat)
            self.assertEqual((row["name"], row["team"], row["heat"]), ("例 太郎", "例大学", 3))
            for altered in (dict(heat, heatNumber=2), dict(heat, rows=[]),
                            dict(heat, rows=[sample, sample]),
                            dict(heat, rows=[dict(sample, result="27:59.99")]),
                            dict(heat, rows=[dict(sample, athlete=dict(sample["athlete"], id=101))])):
                with self.subTest(race=altered), self.assertRaises(ValueError):
                    extract(altered)

    def test_content_and_metadata_are_both_pinned(self):
        data = b"synthetic original"
        entry = dict(sha256=docs.sha256(data), date="2025-01-01", event="10000m",
                     kind="html", layout="rescan-athletics", pages=[2])
        with patch.object(Path, "read_bytes", return_value=json.dumps([entry]).encode()):
            for payload, altered in ((data + b"!", entry), (data, dict(entry, pages=[3])),
                                     (data, dict(entry, date="2026-01-01")),
                                     (data, dict(entry, event="5000m"))):
                with self.assertRaisesRegex(ValueError, "Unapproved result partition"):
                    docs.parse_bytes(payload, altered)

    def test_runnet_query_is_not_a_general_url_exception(self):
        link = "https://result.one.runnet.jp/api/races/345214/categories/001?page=0&num=100&isFixed=true&location=6"
        docs.public_url(link, runnet_page=True)
        for url in [link + "&token=x", link.replace("https:", "http:"),
                    link.replace("true", "false"), link.replace(".jp/", ".jp.example/")]:
            with self.assertRaises(ValueError):
                docs.public_url(url, runnet_page=True)


if __name__ == "__main__":
    unittest.main()
