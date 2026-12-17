import sys
import uuid
import re
import subprocess
import shutil

from pathlib import Path
from mutagen.oggvorbis import OggVorbis
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from imageio_ffmpeg import get_ffmpeg_exe


# ------------------------------------------
# FOLDER CONFIGURATION
# ------------------------------------------

if getattr(sys, "frozen", False):
    executable_folder = Path(sys.executable).parent
    ADDON_FOLDER = next(
        (
            folder
            for folder in (executable_folder, *executable_folder.parents)
            if (folder / "Music").is_dir()
        ),
        executable_folder,
    )
else:
    ADDON_FOLDER = Path(__file__).parent

MUSIC_FOLDER = ADDON_FOLDER / "Music"
SONGS_FILE = ADDON_FOLDER / "RadioAzeroth_Songs.lua"

SUPPORTED_FORMATS = {
    ".ogg",
    ".mp3",
    ".mpa",
    ".mp4",
    ".m4p",
    ".m4a",
}


# ------------------------------------------
# LOAD EXISTING SONG IDS
# ------------------------------------------

def load_existing_song_ids():

    if not SONGS_FILE.exists():
        return {}

    content = SONGS_FILE.read_text(encoding="utf-8")

    pattern = re.compile(
        r'id\s*=\s*"([^"]+)".*?file\s*=\s*"([^"]+)"',
        re.DOTALL
    )

    existing_ids = {}

    for song_id, file_path in pattern.findall(content):

        if "Music\\\\" not in file_path:
            continue

        relative_path = file_path.split("Music\\\\", 1)[1]

        existing_ids[relative_path] = song_id

    return existing_ids


# ------------------------------------------
# FORMAT DURATION
# ------------------------------------------

def format_time(seconds):

    minutes = seconds // 60
    seconds = seconds % 60

    return f"{minutes}:{seconds:02d}"


# ------------------------------------------
# GET AUDIO DURATION
# ------------------------------------------

def get_audio_duration(file_path):

    extension = file_path.suffix.lower()

    if extension == ".ogg":

        audio = OggVorbis(str(file_path))

    elif extension in (".mp3", ".mpa"):

        audio = MP3(str(file_path))

    elif extension in (".mp4", ".m4p", ".m4a"):

        audio = MP4(str(file_path))
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-i", audio,
                "-vn",
                "-c:a", "libmp3lame",
                "-q:a", "2",
                "output.mp3",
            ],
            check=True,
        )

    else:

        raise ValueError(
            f"Unsupported audio format: {extension}"
        )

    return int(audio.info.length)


# ------------------------------------------
# CONVERT AUDIO TO OGG
# ------------------------------------------

def is_drm_protected(file_path):

    with file_path.open("rb") as file:

        while True:

            chunk = file.read(1024 * 1024)

            if not chunk:
                return False

            if b"drms" in chunk:
                return True


def convert_to_ogg(file_path):

    if file_path.suffix.lower() == ".ogg":
        return clean_audio_file_name(file_path)

    if is_drm_protected(file_path):
        raise RuntimeError(
            "Protected/DRM-encoded M4P file; FFmpeg cannot decode it"
        )

    clean_stem = remove_track_number(file_path.stem)
    output_path = file_path.with_name(clean_stem + ".ogg")

    if output_path.exists():
        return output_path

    temporary_path = file_path.with_name(clean_stem + ".converting.ogg")

    if temporary_path.exists():
        temporary_path.unlink()

    print(f"Converting: {file_path.name}")

    result = subprocess.run(
        [
            get_ffmpeg_exe(),
            "-y",
            "-v",
            "error",
            "-i",
            str(file_path),
            "-vn",
            "-map_metadata",
            "-1",
            "-codec:a",
            "libvorbis",
            "-q:a",
            "5",
            str(temporary_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=(
            subprocess.CREATE_NO_WINDOW
            if hasattr(subprocess, "CREATE_NO_WINDOW")
            else 0
        ),
    )

    if result.returncode != 0:
        if temporary_path.exists():
            temporary_path.unlink()
        error_detail = result.stderr.strip()
        if len(error_detail) > 1200:
            error_detail = error_detail[-1200:]
        raise RuntimeError(
            error_detail
            or f"FFmpeg exited with code {result.returncode}"
        )

    temporary_path.replace(output_path)
    print(f"[CONVERTED] {output_path.name}")

    return output_path


# ------------------------------------------
# GENERATE SONG ID
# ------------------------------------------

def generate_song_id(used_ids):

    while True:

        song_id = uuid.uuid4().hex[:8].upper()

        if song_id not in used_ids:
            return song_id


# ------------------------------------------
# ESCAPE LUA STRINGS
# ------------------------------------------

def escape_lua_string(value):

    return (
        value
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def remove_track_number(title):

    return re.sub(
        r"^\d{1,3}(?:\s*[-_.]\s*\d{1,3})?\s*(?:[-._]\s*|\s+)",
        "",
        title,
        count=1,
    )


def clean_audio_file_name(file_path):

    clean_stem = remove_track_number(file_path.stem)

    if clean_stem == file_path.stem:
        return file_path

    target_path = file_path.with_name(clean_stem + file_path.suffix)

    if target_path.exists():

        if target_path != file_path:
            print(
                f"[SKIPPED] Cannot rename {file_path.name}; "
                f"{target_path.name} already exists"
            )

        return file_path

    file_path.rename(target_path)
    print(f"[RENAMED] {file_path.name} -> {target_path.name}")

    return target_path


def wait_for_exit():

    try:

        input("\nPress Enter to exit...")

    except EOFError:

        pass


# ------------------------------------------
# SCAN MUSIC FOLDER
# ------------------------------------------

def scan_music():

    songs = []

    print("=" * 40)
    print("RadioAzeroth Playlist Generator")
    print("=" * 40)
    print()

    if not MUSIC_FOLDER.exists():

        print("ERROR: Music folder not found.")
        print(f"Expected: {MUSIC_FOLDER}")

        wait_for_exit()
        return

    existing_ids = load_existing_song_ids()
    used_ids = set(existing_ids.values())

    music_files = sorted(
        (
            file for file in MUSIC_FOLDER.rglob("*")
            if file.is_file()
            and file.suffix.lower() in SUPPORTED_FORMATS
        ),
        key=lambda file: str(file).lower()
    )

    print(f"Found {len(music_files)} audio files.")
    print()

    for audio_file in music_files:

        try:

            original_relative_path = str(
                audio_file.relative_to(MUSIC_FOLDER)
            ).replace("\\", "\\\\")

            source_relative_path = str(
                audio_file.relative_to(MUSIC_FOLDER)
            ).replace("\\", "\\\\")

            old_ogg_relative_path = str(
                audio_file.with_suffix(".ogg").relative_to(MUSIC_FOLDER)
            ).replace("\\", "\\\\")

            cleaned_relative_path = str(
                audio_file.with_name(
                    remove_track_number(audio_file.stem)
                    + ".ogg"
                ).relative_to(MUSIC_FOLDER)
            ).replace("\\", "\\\\")

            # Convert non-OGG files before creating playlist entries.
            audio_file = convert_to_ogg(audio_file)

            # ----------------------------------
            # GET DURATION
            # ----------------------------------

            duration = get_audio_duration(audio_file)

            # ----------------------------------
            # BUILD RELATIVE PATH
            # ----------------------------------

            relative_music_path = str(
                audio_file.relative_to(MUSIC_FOLDER)
            ).replace("\\", "\\\\")

            # ----------------------------------
            # FIND OR CREATE SONG ID
            # ----------------------------------

            song_id = existing_ids.get(
                relative_music_path
            ) or existing_ids.get(
                source_relative_path
            ) or existing_ids.get(
                original_relative_path
            ) or existing_ids.get(
                old_ogg_relative_path
            ) or existing_ids.get(
                cleaned_relative_path
            )

            if not song_id:

                song_id = generate_song_id(used_ids)
                used_ids.add(song_id)

            # ----------------------------------
            # BUILD WOW FILE PATH
            # ----------------------------------

            wow_path = (
                "Interface\\AddOns\\RadioAzeroth\\Music\\"
                + str(audio_file.relative_to(MUSIC_FOLDER))
                .replace("/", "\\")
            )

            # ----------------------------------
            # CREATE SONG ENTRY
            # ----------------------------------

            songs.append({

                "id": song_id,
                "name": remove_track_number(audio_file.stem),
                "file": wow_path,
                "duration": duration

            })

            print(
                f"[OK] {remove_track_number(audio_file.stem)} "
                f"({format_time(duration)})"
            )

        except Exception as e:

            print(
                f"[FAIL] {audio_file.name}"
            )

            print(f"  {e}")

    # --------------------------------------
    # SORT SONGS
    # --------------------------------------

    songs.sort(
        key=lambda song: song["name"].lower()
    )

    return songs


# ------------------------------------------
# GENERATE LUA FILE
# ------------------------------------------

def generate_lua_file(songs):

    with open(SONGS_FILE, "w", encoding="utf-8") as f:

        f.write("-- =====================================\n")
        f.write("-- AUTO-GENERATED FILE\n")
        f.write("-- DO NOT EDIT MANUALLY\n")
        f.write("-- Generated by Radio Azeroth Music Scanner\n")
        f.write("-- =====================================\n\n")

        f.write("RadioAzerothSongs = {\n")

        for song in songs:

            f.write("    {\n")

            f.write(
                f'        id = "{song["id"]}",\n'
            )

            f.write(
                f'        name = "{escape_lua_string(song["name"])}",\n'
            )

            f.write(
                f'        file = "{escape_lua_string(song["file"])}",\n'
            )

            f.write(
                f'        duration = {song["duration"]},\n'
            )

            f.write("    },\n")

        f.write("}\n")

    print()
    print(
        f"Generated playlist with {len(songs)} songs."
    )

    print(
        f"Saved to: {SONGS_FILE.name}"
    )

# ------------------------------------------
# MOVE NON OGG FILES
# ------------------------------------------

def move_non_ogg_files(music_folder):
    music_folder = Path(music_folder)

    destination = music_folder.parent / "Non-OGG"

    for file in music_folder.rglob("*"):

        if not file.is_file():
            continue

        if file.suffix.lower() == ".ogg":
            continue

        destination.mkdir(parents=True, exist_ok=True)

        target = destination / file.name

        # Prevent overwriting existing files
        counter = 1

        while target.exists():
            target = destination / f"{file.stem}_{counter}{file.suffix}"
            counter += 1

        shutil.move(str(file), str(target))

        print(f"Moved: {file.name}")

# ------------------------------------------
# MAIN
# ------------------------------------------

if __name__ == "__main__":

    songs = scan_music()

    if songs is not None:

        generate_lua_file(songs)

    wait_for_exit()
