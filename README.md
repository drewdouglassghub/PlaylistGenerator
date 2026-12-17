# RadioAzeroth Playlist Generator

This project contains tools for scanning music for the RadioAzeroth World of Warcraft addon and generating its song registry.

## Music Scanner

Run `MusicScanner.exe` to scan the `Music` folder, convert supported audio files, and generate `RadioAzeroth_Songs.lua`. The executable is self-contained and does not require a separate Python installation.

Place the executable with the RadioAzeroth addon folder:

```text
Interface/
`-- AddOns/
    `-- RadioAzeroth/
        |-- Music/
        |-- MusicScanner.exe
        `-- RadioAzeroth_Songs.lua
```

The executable detects the addon folder automatically.

### Supported file types

The scanner searches the `Music` folder recursively and supports:

- `.ogg`
- `.mp3`
- `.mpa`
- `.mp4`
- `.m4p` -- Typically encrypted and will fail when converting.
- `.m4a`

File extensions are matched case-insensitively. Leading track numbers are removed from displayed song names. Generated entries are sorted alphabetically by the displayed song name.

### Audio conversion

Non-OGG audio files are converted to `.ogg` with FFmpeg before they are added to the registry. Leading track numbers are removed from both existing and converted file names, and the converted file keeps the same folder.

- Existing `.ogg` files are used without conversion; leading track numbers are removed from their file names.
- Converted audio is encoded as Vorbis Ogg at quality level 5.
- Original source files remain in the `Music` folder.
- `.m4p` files protected by DRM are skipped because FFmpeg cannot decode them.
- Conversion failures are reported individually and do not stop the rest of the scan.

### Music registry

The scanner writes the `RadioAzerothSongs` table to `RadioAzeroth_Songs.lua`. The generated file is the music registry for RadioAzeroth and should not be edited manually.

Each entry contains:

- `id`: A stable eight-character song identifier
- `name`: The displayed song name
- `file`: The World of Warcraft addon path
- `duration`: The track length in seconds

Existing IDs are preserved when the converted or source file's relative path matches a path in `RadioAzeroth_Songs.lua`. New IDs are generated for paths that are not already registered.

## Music folder structure

```text
RadioAzeroth/
|-- Music/
|   |-- Artist/
|   |   `-- Song.mp3
|   `-- Another Song.ogg
|-- MusicScanner.exe
`-- RadioAzeroth_Songs.lua
```

Nested folders are supported. The registry uses paths relative to `Music`, for example:

```lua
file = "Interface\\AddOns\\RadioAzeroth\\Music\\Artist\\Song.ogg"
```

## Source setup

Source setup is only needed when modifying or building the scanner:

```powershell
py -m pip install -r requirements.txt
py MusicScanner.py
```
