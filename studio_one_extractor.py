#!/usr/bin/env python3
"""
Studio One DAW File Extractor
Extracts metadata, tracks, plugins, and presets from .song files

python3 studio_one_extractor.py <song_file> [--json|--markdown|--all]
"""

import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Any
import json

class StudioOneExtractor:
    def __init__(self, song_file_path: str):
        self.song_file = Path(song_file_path)
        self.data = {}
        
    def extract(self) -> Dict[str, Any]:
        """Extract all data from the studio one file"""
        with zipfile.ZipFile(self.song_file, 'r') as zf:
            # Extract metadata
            self.data['metadata'] = self._parse_metainfo(zf)
            
            # Extract song structure
            self.data['song'] = self._parse_song(zf)
            
            # Extract mixer/tracks
            self.data['tracks'] = self._parse_mixer(zf)
            
            # Extract notes
            if 'notes.txt' in zf.namelist():
                self.data['notes'] = zf.read('notes.txt').decode('utf-8', errors='ignore')
            
        return self.data
    
    def _parse_xml_safe(self, xml_string: str) -> ET.Element:
        """Parse XML with better error handling for entities"""
        from html import unescape
        # Unescape HTML entities first
        xml_string = unescape(xml_string)
        # Remove namespace prefixes that might cause issues
        xml_string = xml_string.replace(' x:id=', ' id=')
        return ET.fromstring(xml_string)
    
    def _parse_metainfo(self, zf: zipfile.ZipFile) -> Dict[str, Any]:
        """Parse metadata from metainfo.xml"""
        metainfo_xml = zf.read('metainfo.xml').decode('utf-8')
        root = self._parse_xml_safe(metainfo_xml)
        
        metadata = {}
        for attr in root.findall('Attribute'):
            attr_id = attr.get('id')
            value = attr.get('value')
            metadata[attr_id] = value
        
        return metadata
    
    def _parse_song(self, zf: zipfile.ZipFile) -> Dict[str, Any]:
        """Parse song structure from song.xml"""
        song_xml = zf.read('Song/song.xml').decode('utf-8')
        root = self._parse_xml_safe(song_xml)
        
        song_data = {
            'markers': [],
            'arrangements': [],
            'time_signatures': []
        }

        for segment in root.findall('.//TimeSignatureMap/TimeSignatureMapSegment'):
            song_data['time_signatures'].append({
                'start': segment.get('start', '0'),
                'numerator': segment.get('numerator'),
                'denominator': segment.get('denominator'),
                'anchor': segment.get('anchor')
            })
        
        # Extract markers
        marker_track = root.find('.//MarkerTrack')
        if marker_track is not None:
            for marker in marker_track.findall('MarkerEvent'):
                song_data['markers'].append({
                    'name': marker.get('name'),
                    'start': marker.get('start'),
                    'type': marker.get('markerType'),
                    'time_format': marker.get('timeFormat', marker_track.get('timeFormat'))
                })
        
        # Extract arrangement regions
        arranger_track = root.find('.//ArrangerTrack')
        if arranger_track is not None:
            for event in arranger_track.findall('ArrangerEvent'):
                song_data['arrangements'].append({
                    'name': event.get('name'),
                    'start': event.get('start'),
                    'length': event.get('length'),
                    'time_format': event.get('timeFormat', arranger_track.get('timeFormat'))
                })
        
        return song_data
    
    def _parse_mixer(self, zf: zipfile.ZipFile) -> List[Dict[str, Any]]:
        """Parse tracks and plugins from audiomixer.xml"""
        mixer_xml = zf.read('Devices/audiomixer.xml').decode('utf-8')
        root = self._parse_xml_safe(mixer_xml)
        
        tracks = []
        
        # Parse audio tracks
        for track_elem in root.findall('.//AudioTrackChannel'):
            track = {
                'type': 'AudioTrack',
                'name': track_elem.get('name'),
                'label': track_elem.get('label'),
                'gain': self._format_track_value(track_elem.get('gain')),
                'pan': self._format_track_value(track_elem.get('pan')),
                'mute': track_elem.get('mute'),
                'solo': track_elem.get('solo'),
                'color': track_elem.get('color'),
                'plugins': []
            }
            
            # Extract plugins from Inserts
            for plugin_elem in track_elem.findall('.//Attributes[@name]'):
                plugin_name = plugin_elem.get('name')
                if plugin_name and plugin_name.startswith('FX'):
                    plugin_data = self._extract_plugin_info(plugin_elem)
                    if plugin_data:
                        track['plugins'].append(plugin_data)
            
            tracks.append(track)
        
        return tracks
    
    @staticmethod
    def _format_track_value(value: str | None) -> str | None:
        return f"{Decimal(value):.2f}" if value is not None else None

    def _extract_plugin_info(self, plugin_elem: ET.Element) -> Dict[str, str | None] | None:
        """Extract plugin name and preset from plugin element"""
        plugin_data = {'fx_slot': plugin_elem.get('name')}
        
        # Get plugin name from multiple possible locations
        device_data = plugin_elem.find('.//Attributes[@name="deviceData"]')
        if device_data is not None:
            plugin_data['name'] = device_data.get('name')
        
        # Also try classInfo for plugin name
        if 'name' not in plugin_data:
            class_info = plugin_elem.find('.//Attributes[@id="classInfo"]')
            if class_info is not None:
                plugin_data['name'] = class_info.get('name')
        
        # Get preset path
        preset_path = plugin_elem.find('.//String[@id="presetPath"]')
        if preset_path is not None:
            plugin_data['preset_path'] = preset_path.get('text')
        
        # Get preset name
        presets = plugin_elem.find('.//Attributes[@id="Presets"]')
        if presets is not None:
            plugin_data['preset_name'] = presets.get('pname')
        
        return plugin_data if plugin_data.get('name') or plugin_data.get('preset_path') else None
    
    def to_json(self, output_file: str | None = None) -> str:
        """Convert extracted data to JSON"""
        json_str = json.dumps(self.data, indent=2)
        
        if output_file:
            with open(output_file, 'w') as f:
                f.write(json_str)
        
        return json_str
    
    def to_markdown(self, output_file: str | None = None) -> str:
        """Convert extracted data to Markdown format"""
        md = self.data.get('metadata', {})
        tracks = self.data.get('tracks', [])
        song = self.data.get('song', {})
        markers = song.get('markers', [])
        arrangements = song.get('arrangements', [])
        signatures = song.get('time_signatures', [])
        
        lines = [
            f"# {md.get('Media:Title', 'Untitled')}",
            f"**Artist:** {md.get('Media:Artist', 'N/A')}  ",
            f"**Album:** {md.get('Media:Album', 'N/A')}  ",
            f"**Genre:** {md.get('Media:Genre', 'N/A')}  ",
            f"**Composer:** {md.get('Media:Composer', 'N/A')}",
            "",
            "## Audio Properties",
            "",
            "| Property | Value |",
            "|----------|-------|",
            f"| **Tempo** | {md.get('Media:Tempo', 'N/A')} BPM |",
            f"| **Sample Rate** | {md.get('Media:SampleRate', 'N/A')} Hz |",
            f"| **Bit Depth** | {md.get('Media:BitDepth', 'N/A')} bit |",
            f"| **Time Signature** | {md.get('Media:TimeSignatureNumerator', '?')}/{md.get('Media:TimeSignatureDenominator', '?')} |",
            f"| **Length** | {float(md.get('Media:Length', 0)):.2f}s ({self._seconds_to_time(float(md.get('Media:Length', 0)))}) |",
            f"| **Track Count** | {len([t for t in tracks if 'Input' not in t.get('label', '')])} |",
            "",
            "## Tracks",
            "",
            "| Track | Gain | Pan | Mute | Solo | Plugins |",
            "|-------|------|-----|------|------|---------|",
        ]
        
        for track in sorted(tracks, key=lambda t: t.get('label', '')):
            if 'Input' not in track.get('label', ''):
                track_name = track.get('label', track.get('name', 'Unnamed'))
                gain = track.get('gain', '1')
                pan = track.get('pan', '0')
                mute = '✓' if track.get('mute') == '1' else ''
                solo = '✓' if track.get('solo') == '1' else ''
                
                # Format plugins
                plugins_list = track.get('plugins', [])
                if plugins_list:
                    plugin_names = []
                    for plugin in plugins_list:
                        plugin_name = plugin.get('name', 'Unknown')
                        if plugin.get('preset_name'):
                            plugin_names.append(f"{plugin_name} ({plugin.get('preset_name')})")
                        else:
                            plugin_names.append(plugin_name)
                    plugins_str = '<br>'.join(plugin_names)
                else:
                    plugins_str = ''
                
                lines.append(f"| {track_name} | {gain} | {pan} | {mute} | {solo} | {plugins_str} |")
        
        start = next((marker for marker in markers if marker.get('type') == '2'), None)
        end = next((marker for marker in markers if marker.get('type') == '3'), None)
        bounds = None
        if start and end and start.get('time_format') == end.get('time_format') == '2':
            bounds = (Decimal(start.get('start') or '0'), Decimal(end.get('start') or '0'))

        if markers:
            lines.extend(["", "## Markers", "", "| Marker | Position |", "|--------|----------|"])
            for marker in sorted(markers, key=self._timeline_sort_key):
                position = self._format_position(
                    marker.get('start'), marker.get('time_format'), signatures, bounds
                )
                lines.append(f"| {marker.get('name') or 'Unnamed'} | {position} |")

        if arrangements:
            lines.extend(["", "## Arranger Sections", "", "| Section | Start | Length |", "|---------|-------|--------|"])
            for section in sorted(arrangements, key=self._timeline_sort_key):
                position = self._format_position(
                    section.get('start'), section.get('time_format'), signatures, bounds
                )
                length = self._format_section_length(section, signatures)
                lines.append(f"| {section.get('name') or 'Unnamed'} | {position} | {length} |")
        
        markdown = "\n".join(lines)
        
        if output_file:
            with open(output_file, 'w') as f:
                f.write(markdown)
        
        return markdown

    @staticmethod
    def _number_string(value: Decimal) -> str:
        if not value:
            return '0'
        text = format(value.quantize(Decimal('0.000001')), 'f')
        return text.rstrip('0').rstrip('.') if '.' in text else text

    @staticmethod
    def _timeline_sort_key(event: dict) -> tuple:
        if event.get('time_format') == '2':
            return (0, Decimal(event.get('start') or '0'))
        return (1, Decimal(0))

    @staticmethod
    def _initial_meter(signatures: list, start: Decimal, end: Decimal) -> tuple[Decimal, Decimal] | None:
        if not signatures or start < 0:
            return None
        segments = sorted(signatures, key=lambda segment: Decimal(segment['start']))
        first = segments[0]
        if Decimal(first['start']) != 0 or first['anchor'] not in (None, '1'):
            return None
        if any(Decimal(segment['start']) <= start or Decimal(segment['start']) < end
                for segment in segments[1:]):
            return None
        numerator = int(first['numerator'])
        denominator = int(first['denominator'])
        if numerator <= 0 or denominator <= 0:
            raise ValueError("Invalid time signature")
        return Decimal(numerator), Decimal(denominator)

    @classmethod
    def _format_position(cls, value, time_format, signatures, bounds) -> str:
        raw = value if value is not None else '0'
        if time_format != '2':
            return f"{raw} (time format {time_format or 'unknown'})"
        position = Decimal(raw).quantize(Decimal('0.000001'))
        if bounds and not bounds[0] <= position <= bounds[1]:
            return f"{cls._number_string(position)} quarter-note beats (outside song bounds)"
        meter = cls._initial_meter(signatures, position, position)
        if meter is None:
            return f"{cls._number_string(position)} quarter-note beats"
        numerator, denominator = meter
        beats_per_bar = numerator * 4 / denominator
        bar_index = int(position // beats_per_bar)
        beat = (position - bar_index * beats_per_bar) * denominator / 4 + 1
        return f"Bar {bar_index + 1}, beat {cls._number_string(beat)}"

    @classmethod
    def _format_section_length(cls, section, signatures) -> str:
        raw_length = section.get('length')
        if raw_length is None:
            return 'Unavailable'
        if section.get('time_format') != '2':
            return f"{raw_length} (time format {section.get('time_format') or 'unknown'})"
        start = Decimal(section.get('start') or '0').quantize(Decimal('0.000001'))
        length = Decimal(raw_length).quantize(Decimal('0.000001'))
        meter = cls._initial_meter(signatures, start, start + length)
        if meter is None:
            return f"{cls._number_string(length)} quarter-note beats"
        numerator, denominator = meter
        bars = length / (numerator * 4 / denominator)
        unit = 'bar' if bars == 1 else 'bars'
        return f"{cls._number_string(bars)} {unit}"
    
    @staticmethod
    def _seconds_to_time(seconds: float) -> str:
        """Convert seconds to MM:SS format"""
        mins = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{mins}:{secs:02d}"
    
    def print_summary(self):
        """Print a human-readable summary"""
        md = self.data.get('metadata', {})
        
        print("\n" + "="*60)
        print("STUDIO ONE PROJECT SUMMARY")
        print("="*60)
        
        print(f" METADATA")
        print(f"  Title: {md.get('Media:Title', 'N/A')}")
        print(f"  Artist: {md.get('Media:Artist', 'N/A')}")
        print(f"  Album: {md.get('Media:Album', 'N/A')}")
        print(f"  Composer: {md.get('Media:Composer', 'N/A')}")
        print(f"  Genre: {md.get('Media:Genre', 'N/A')}")
        print(f"  Year: {md.get('Media:Year', 'N/A')}")
        
        print(f" AUDIO PROPERTIES")
        print(f"  Tempo: {md.get('Media:Tempo', 'N/A')} BPM")
        print(f"  Sample Rate: {md.get('Media:SampleRate', 'N/A')} Hz")
        print(f"  Bit Depth: {md.get('Media:BitDepth', 'N/A')} bit")
        print(f"  Time Signature: {md.get('Media:TimeSignatureNumerator', '?')}/{md.get('Media:TimeSignatureDenominator', '?')}")
        print(f"  Length: {float(md.get('Media:Length', 0)):.2f} seconds")
        print(f"  Track Count: {md.get('Media:TrackCount', 'N/A')}")
        
        print(f" PRODUCTION INFO")
        print(f"  Creator: {md.get('Document:Creator', 'N/A')}")
        print(f"  Generator: {md.get('Document:Generator', 'N/A')}")
        
        # Tracks
        tracks = self.data.get('tracks', [])
        print(f" TRACKS ({len(tracks)} total)")
        for track in tracks:
            if track.get('label') and 'Input' not in track.get('label', ''):
                plugins_str = f" - {len(track.get('plugins', []))} plugins" if track.get('plugins') else ""
                print(f"  • {track.get('label')}{plugins_str}")
        
        # Markers
        markers = self.data.get('song', {}).get('markers', [])
        if markers:
            print(f" MARKERS ({len(markers)} total)")
            for marker in markers[:10]:  # Show first 10
                print(f"  • {marker.get('name')} @ {marker.get('start')}")
        
        print("\n" + "="*60 + "\n")


if __name__ == '__main__':
    import sys
    from tkinter import Tk, filedialog
    
    # Try to get file from command line argument
    song_file = None
    
    if len(sys.argv) > 1 and not sys.argv[1].startswith('--'):
        song_file = sys.argv[1]
    else:
        # Open file picker dialog
        root = Tk()
        root.withdraw()  # Hide the root window
        root.attributes('-topmost', True)  # Keep dialog on top
        
        song_file = filedialog.askopenfilename(
            title="Select a Studio One .song file",
            filetypes=[("Studio One Files", "*.song"), ("All Files", "*.*")]
        )
        
        root.destroy()
        
        if not song_file:
            print("No file selected. Exiting.")
            sys.exit(1)
    
    format_type = 'all'  # default
    
    # Parse format options whether the project path was supplied or selected
    for arg in sys.argv[1:]:
        if arg == '--json':
            format_type = 'json'
            break
        elif arg == '--markdown':
            format_type = 'markdown'
            break
        elif arg == '--all':
            format_type = 'all'
            break
    
    extractor = StudioOneExtractor(song_file)
    data = extractor.extract()
    
    extractor.print_summary()
    
    # Create extractions folder if it doesn't exist
    extractions_folder = Path.cwd() / 'extractions'
    extractions_folder.mkdir(exist_ok=True)
    
    # Use just the filename (without path) in the extractions folder
    file_stem = Path(song_file).stem
    
    if format_type in ['json', 'all']:
        json_file = extractions_folder / f"{file_stem}_data.json"
        extractor.to_json(str(json_file))
        print(f"JSON data saved to: {json_file}")
    
    if format_type in ['markdown', 'all']:
        md_file = extractions_folder / f"{file_stem}_info.md"
        extractor.to_markdown(str(md_file))
        print(f"Markdown summary saved to: {md_file}")
