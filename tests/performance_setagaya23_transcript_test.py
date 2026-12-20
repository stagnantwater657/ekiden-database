"""A Setagaya scan can replay only its reviewed date, pages and transcript bytes."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import setagaya23_transcript as transcript


class SetagayaTranscript(unittest.TestCase):
    def test_exact_partition_and_allowlisted_transcription(self):
        pdf = b"%PDF-test"
        digest = hashlib.sha256(pdf).hexdigest()
        entry = dict(date="2023-04-08", kind="track-pdf", event="10000m", pages=[20],
                     layout=transcript.LAYOUT, sha256=digest, path="scan.pdf")
        row = dict(rank=1, bib=9, name="例 健太", team="例大学",
                   time="30:25.39", reviewed=True)
        data = json.dumps([[row]]).encode()
        metadata = {k: v for k, v in entry.items() if k != "path"}
        pin = {"10000m": dict(entry=metadata, transcript_sha256=hashlib.sha256(data).hexdigest())}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.pdf"
            sidecar = path.with_name(path.name + ".rows.json")
            sidecar.write_bytes(data)
            pins = Path(folder) / "official.json"
            pins.write_text(json.dumps(pin), encoding="utf-8")
            with patch.multiple(transcript, ORIGINAL=digest, PINS=pins, COUNTS={"10000m": (1,)}):
                parsed, = transcript.parse(path, pdf, entry)
                self.assertEqual((parsed["locator"], parsed["heat"], parsed["bib"]),
                                 ("page/20/row/1", 1, "9"))
                for changed in (dict(entry, pages=[21]), dict(entry, date="2023-04-09"),
                                dict(entry, url="https://example.invalid")):
                    with self.assertRaises(ValueError):
                        transcript.parse(path, pdf, changed)
                with self.assertRaises(ValueError):
                    transcript.parse(path, pdf + b"changed", entry)
                sidecar.write_bytes(data + b" ")
                with self.assertRaisesRegex(ValueError, "transcript digest mismatch"):
                    transcript.parse(path, pdf, entry)


if __name__ == "__main__":
    unittest.main()
