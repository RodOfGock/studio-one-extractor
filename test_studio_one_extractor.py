"""Run with: python3 -m unittest -v test_studio_one_extractor

Tests use temporary, synthetic song files to check output formats, track values,
and timeline reporting. Tkinter must be installed, but no file picker is opened
and no real Studio One projects are needed.
"""

import contextlib
import io
import json
import runpy
import sys
import tempfile
import tkinter
import unittest
import zipfile
from pathlib import Path
from tkinter import filedialog
from unittest.mock import patch

from studio_one_extractor import StudioOneExtractor


SCRIPT = Path(__file__).with_name("studio_one_extractor.py")


class OutputFormatTests(unittest.TestCase):
    def test_format_options_with_and_without_project_path(self):
        cases = [
            (None, [], {"test_data.json", "test_info.md"}),
            (None, ["--json"], {"test_data.json"}),
            (None, ["--markdown"], {"test_info.md"}),
            (None, ["--all"], {"test_data.json", "test_info.md"}),
            ("path", ["--json"], {"test_data.json"}),
        ]
        for path_arg, options, expected in cases:
            with self.subTest(path_arg=path_arg, options=options):
                with tempfile.TemporaryDirectory() as directory:
                    workdir = Path(directory)
                    song = workdir / "test.song"
                    with zipfile.ZipFile(song, "w") as archive:
                        archive.writestr("metainfo.xml", "<MetaInfo />")
                        archive.writestr("Song/song.xml", "<Song />")
                        archive.writestr("Devices/audiomixer.xml", "<Mixer />")

                    args = [str(SCRIPT)]
                    if path_arg:
                        args.append(str(song))
                    args.extend(options)
                    with (
                        patch.object(sys, "argv", args),
                        patch.object(Path, "cwd", return_value=workdir),
                        patch.object(tkinter, "Tk"),
                        patch.object(filedialog, "askopenfilename", return_value=str(song)) as picker,
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        runpy.run_path(str(SCRIPT), run_name="__main__")

                    self.assertEqual(
                        {file.name for file in (workdir / "extractions").iterdir()},
                        expected,
                    )
                    self.assertEqual(picker.call_count, 0 if path_arg else 1)


class TrackValueTests(unittest.TestCase):
    def test_gain_and_pan_are_rounded_in_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as directory:
            song = Path(directory) / "test.song"
            with zipfile.ZipFile(song, "w") as archive:
                archive.writestr("metainfo.xml", "<MetaInfo />")
                archive.writestr("Song/song.xml", "<Song />")
                archive.writestr(
                    "Devices/audiomixer.xml",
                    """<Mixer>
                        <AudioTrackChannel label="Guitar" gain="1.50390148162841796875" pan="0.5" />
                        <AudioTrackChannel label="Bass" gain="0.4869556128" pan="0.841" />
                        <AudioTrackChannel label="Missing" />
                    </Mixer>""",
                )

            extractor = StudioOneExtractor(str(song))
            data = extractor.extract()
            json_data = json.loads(extractor.to_json())
            markdown = extractor.to_markdown()

            for tracks in (data["tracks"], json_data["tracks"]):
                self.assertEqual((tracks[0]["gain"], tracks[0]["pan"]), ("1.50", "0.50"))
                self.assertEqual((tracks[1]["gain"], tracks[1]["pan"]), ("0.49", "0.84"))
                self.assertEqual((tracks[2]["gain"], tracks[2]["pan"]), (None, None))
            self.assertIn("| Guitar | 1.50 | 0.50 |", markdown)
            self.assertIn("| Bass | 0.49 | 0.84 |", markdown)


class TimelineReportTests(unittest.TestCase):
    def test_markers_and_arranger_sections_use_distinct_timeline_units(self):
        with tempfile.TemporaryDirectory() as directory:
            song = Path(directory) / "test.song"
            with zipfile.ZipFile(song, "w") as archive:
                archive.writestr("metainfo.xml", "<MetaInfo />")
                archive.writestr(
                    "Song/song.xml",
                    """<Song>
                        <TimeSignatureMap>
                            <TimeSignatureMapSegment start="0" numerator="4" denominator="4" anchor="1" />
                            <TimeSignatureMapSegment start="2400420" numerator="4" denominator="4" anchor="1" />
                        </TimeSignatureMap>
                        <MarkerTrack timeFormat="2">
                            <MarkerEvent markerType="2" name="Start" />
                            <MarkerEvent markerType="3" name="End" start="788" />
                            <MarkerEvent markerType="0" name="END A" start="2400364" />
                            <MarkerEvent markerType="0" name="INTRO" start="243.99999999999997" />
                        </MarkerTrack>
                        <ArrangerTrack timeFormat="2">
                            <ArrangerEvent name="A" start="8" length="16" />
                        </ArrangerTrack>
                    </Song>""",
                )
                archive.writestr("Devices/audiomixer.xml", "<Mixer />")

            extractor = StudioOneExtractor(str(song))
            extractor.extract()
            markdown = extractor.to_markdown()
            json_data = json.loads(extractor.to_json())

            self.assertIn("## Markers", markdown)
            self.assertIn("| Start | Bar 1, beat 1 |", markdown)
            self.assertIn("| End | Bar 198, beat 1 |", markdown)
            self.assertIn("| INTRO | Bar 62, beat 1 |", markdown)
            self.assertIn("| END A | 2400364 quarter-note beats (outside song bounds) |", markdown)
            self.assertIn("## Arranger Sections", markdown)
            self.assertIn("| A | Bar 3, beat 1 | 4 bars |", markdown)
            self.assertLess(markdown.index("| INTRO |"), markdown.index("| End |"))
            self.assertLess(markdown.index("| End |"), markdown.index("| END A |"))
            self.assertEqual(json_data["song"]["markers"][2]["start"], "2400364")
            self.assertEqual(json_data["song"]["arrangements"][0]["length"], "16")

    def test_six_eight_meter_uses_eighth_note_beats(self):
        with tempfile.TemporaryDirectory() as directory:
            song = Path(directory) / "test.song"
            with zipfile.ZipFile(song, "w") as archive:
                archive.writestr("metainfo.xml", "<MetaInfo />")
                archive.writestr(
                    "Song/song.xml",
                    """<Song>
                        <TimeSignatureMap>
                            <TimeSignatureMapSegment start="0" numerator="6" denominator="8" />
                        </TimeSignatureMap>
                        <MarkerTrack timeFormat="2">
                            <MarkerEvent name="Second beat" start="0.5" />
                            <MarkerEvent name="Second bar" start="3" />
                        </MarkerTrack>
                        <ArrangerTrack timeFormat="2">
                            <ArrangerEvent name="Section" start="3" length="6" />
                        </ArrangerTrack>
                    </Song>""",
                )
                archive.writestr("Devices/audiomixer.xml", "<Mixer />")

            extractor = StudioOneExtractor(str(song))
            extractor.extract()
            markdown = extractor.to_markdown()

            self.assertIn("| Second beat | Bar 1, beat 2 |", markdown)
            self.assertIn("| Second bar | Bar 2, beat 1 |", markdown)
            self.assertIn("| Section | Bar 2, beat 1 | 2 bars |", markdown)

    def test_unknown_or_changed_meter_is_not_mislabeled_as_bars(self):
        with tempfile.TemporaryDirectory() as directory:
            song = Path(directory) / "test.song"
            with zipfile.ZipFile(song, "w") as archive:
                archive.writestr("metainfo.xml", "<MetaInfo />")
                archive.writestr(
                    "Song/song.xml",
                    """<Song>
                        <TimeSignatureMap>
                            <TimeSignatureMapSegment start="0" numerator="4" denominator="4" />
                            <TimeSignatureMapSegment start="16" numerator="3" denominator="4" />
                        </TimeSignatureMap>
                        <MarkerTrack timeFormat="2">
                            <MarkerEvent name="After change" start="20" />
                            <MarkerEvent name="Other format" start="10" timeFormat="1" />
                        </MarkerTrack>
                        <ArrangerTrack timeFormat="2">
                            <ArrangerEvent name="Across change" start="8" length="12" />
                        </ArrangerTrack>
                    </Song>""",
                )
                archive.writestr("Devices/audiomixer.xml", "<Mixer />")

            extractor = StudioOneExtractor(str(song))
            extractor.extract()
            markdown = extractor.to_markdown()

            self.assertIn("| After change | 20 quarter-note beats |", markdown)
            self.assertIn("| Other format | 10 (time format 1) |", markdown)
            self.assertIn("| Across change | Bar 3, beat 1 | 12 quarter-note beats |", markdown)


if __name__ == "__main__":
    unittest.main()
