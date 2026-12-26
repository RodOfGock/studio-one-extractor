# Studio One Extractor

A Python utility that reads a PreSonus Studio One `.song` project and extracts project metadata, audio properties, tracks, plug-ins, arrangement markers, arrangement regions, and embedded notes.

The script prints a summary in the terminal and can save the extracted data as JSON and Markdown.

## Features

- Displays project title, artist, album, composer, genre, and year
- Reports tempo, sample rate, bit depth, time signature, and project length
- Lists mixer tracks, gain, pan, mute/solo status, and plug-ins
- Includes plug-in names and preset names where available
- Extracts arrangement markers and arrangement regions
- Reads `notes.txt` when it is stored in the project package
- Opens a native file picker when no project path is supplied

## Requirements

- Python 3.10 or newer
- Tkinter for all command-line usage, including when a project path is supplied
- A graphical environment when using the file picker

No third-party Python packages are required. Tkinter is included with many Python installations, but some distributions require it to be installed separately. Make sure the Python interpreter running the script has Tkinter available.

## Installation

Clone or download this repository, then run the script directly:

```bash
git clone https://github.com/RodOfGock/studio-one-extractor
cd studio-one-extractor
python3 studio_one_extractor.py
```

On macOS or Linux, virtual environments can be used as usual:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 studio_one_extractor.py
```

## Usage

Run without arguments to open a Studio One file-picker dialog:

```bash
python3 studio_one_extractor.py
```

Provide a project path to skip the file picker:

```bash
python3 studio_one_extractor.py "/path/to/My Project.song"
```

By default, the script creates both JSON and Markdown reports. You can choose only one output format:

```bash
# JSON only
python3 studio_one_extractor.py "/path/to/My Project.song" --json

# Markdown only
python3 studio_one_extractor.py "/path/to/My Project.song" --markdown

# JSON and Markdown
python3 studio_one_extractor.py "/path/to/My Project.song" --all
```

The format option can also be used without a project path:

```bash
python3 studio_one_extractor.py --json
```

## Output

Files are written to an `extractions/` directory inside the current working directory. The script creates the directory automatically if it does not exist.

Given `My Project.song`, the generated names are:

```text
extractions/
├── My Project_data.json
└── My Project_info.md
```

The JSON file contains:

- `metadata`: values found in `metainfo.xml`
- `song.markers`: marker names, original positions, types, and time formats
- `song.arrangements`: arranger-section names, original positions, lengths, and time formats
- `song.time_signatures`: the song's time-signature map
- `tracks`: track properties and plug-in details
- `notes`: embedded project notes, when `notes.txt` exists

The Markdown file provides a readable project summary, an audio-properties table, a track table, and separate lists of markers and arranger sections.

Where the time format and initial time signature are known, positions are shown as one-based bars and beats and section lengths as bars. Other values are shown in their original units instead of being guessed, including positions after a time-signature change. Markers outside the song's Start and End bounds are retained and labelled.

## Running Tests

From the project directory, run:

```bash
python3 -m unittest -v test_studio_one_extractor
```

The tests use temporary, synthetic song files to check output formats, track values, and timeline reporting. Tkinter must be installed, but the tests do not open a file picker or require real Studio One projects.

## Python API

The extractor can also be used as a Python module:

```python
from studio_one_extractor import StudioOneExtractor

extractor = StudioOneExtractor("/path/to/My Project.song")
data = extractor.extract()

extractor.print_summary()
extractor.to_json("project.json")
extractor.to_markdown("project.md")

print(data["metadata"])
```

## How It Works

A `.song` file is a ZIP-based Studio One package. The script reads these internal
files:

| Internal file | Extracted content |
| --- | --- |
| `metainfo.xml` | Project and media metadata |
| `Song/song.xml` | Marker and arranger-track data |
| `Devices/audiomixer.xml` | Mixer tracks and plug-in information |
| `notes.txt` | Optional embedded project notes |

XML entities are decoded and namespace handling is normalized before parsing.
The script does not modify or replace the original Studio One project.

## Notes and Limitations

- Tested with original, unconverted Studio One projects from versions 3 through 7. Other versions may use different project structures.
- This tool extracts information from the project package; it does not open Studio One or load plug-ins.
- Extraction quality depends on the Studio One file format and whether the relevant XML fields exist in a particular project.
- Plug-in names, preset names, and preset paths are detected only when matching Studio One XML structures are present.
- Numeric values are returned as strings in JSON. Track gain and pan are rounded to the nearest two decimal places in both JSON and Markdown.
- The terminal summary excludes input tracks and lists up to ten markers.
- If a project package is missing a required XML entry or has an unsupported structure, extraction can fail with a `ZipFile`, decoding, or XML parsing error.

## Disclaimer

This is an independent project, originally created for personal and educational purposes. It is not affiliated with or endorsed by PreSonus or Fender. Studio One and PreSonus are trademarks of their respective owners.

## License

This project is licensed under the [MIT License](LICENSE).

## Personal Note

I originally wrote a version of this script a couple of years ago to document my Studio One projects. I no longer use Studio One, although I keep it around for legacy work.

I recently dug the code out and tested it against original projects from Studio One 3 through version 7. It works well for finding the information I need without opening a song.

My approach was to run the script against each project and keep the resulting Markdown files together in a separate folder. Whenever I needed to check something, I could simply open the relevant file instead of the song.

I was going to delete it but figured someone out there might find it of use!

---
**Steven McCabe**, December 2026
