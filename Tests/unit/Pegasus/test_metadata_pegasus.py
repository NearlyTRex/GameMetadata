"""Every Pegasus metadata file under Pegasus/ holds the fields JoyBox needs for each of its games.

JoyBox keeps only entries with its metadata_keys_minimum: game, file, and the platform, which comes
from the file's collection header. Any entry missing one of its metadata_keys_downloadable is
fetched again from GameFAQs and TheGamesDB on every scan, so those are required too. Asset paths are
not checked: the assets live only on the machine that runs JoyBox.
"""

import collections
import pathlib

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
PEGASUS_ROOT = REPO_ROOT / "Pegasus"
JSON_ROOT = REPO_ROOT / "Json"
METADATA_NAME = "metadata.pegasus.txt"

# JoyBox's metadata_keys_minimum, less the platform, which the collection header gives
ENTRY_MINIMUM_KEYS = ("game", "file")

# JoyBox's metadata_keys_downloadable, by the Pegasus field each is written to
ENTRY_DOWNLOADABLE_FIELDS = (
    "developer",
    "publisher",
    "genre",
    "description",
    "release",
    "players",
    "x-co-op",
)


def metadata_files():
    """Every Pegasus metadata file, one per platform."""
    return sorted(PEGASUS_ROOT.rglob(METADATA_NAME))


def parse_fields(block):
    """The top-level fields of one blank-line separated block.

    The description's text sits on the indented lines below its field, joined here by spaces.
    """
    fields = {}
    last_key = None
    for line in block.split("\n"):
        key, colon, value = line.partition(":")
        if line.startswith(" ") and last_key == "description":
            fields["description"] = f"{fields['description']} {line.strip()}".strip()
        elif colon and not line.startswith(" "):
            last_key = key.strip()
            fields.setdefault(last_key, value.strip())
    return fields


def parse_metadata(text):
    """The header fields and the entry blocks of a Pegasus metadata file, as JoyBox splits it."""
    header, *entries = text.split("\n\n")
    return parse_fields(header), [parse_fields(block) for block in entries if block.strip()]


def header_problems(header, platform_dir):
    """What is wrong with a metadata file's header, for the platform folder it sits in."""
    category, subcategory = platform_dir.parent.name, platform_dir.name
    allowed = {subcategory, f"{category} - {subcategory}"}
    problems = []
    if header.get("collection") not in allowed:
        problems.append(f"collection is {header.get('collection')!r}, not {subcategory!r}")
    if not header.get("launch"):
        problems.append("no launch command")
    return problems


def entry_problems(entry, json_prefix):
    """What keeps one entry from holding the minimum, given where its JSON files must live."""
    missing = [key for key in ENTRY_MINIMUM_KEYS if not entry.get(key)]
    if missing:
        return [f"{entry.get('game', '<no game>')}: no {', '.join(missing)}"]
    game, file = entry["game"], entry["file"]
    json_path = pathlib.PurePosixPath(file)
    if not file.startswith(json_prefix):
        return [f"{game}: file {file} is not under {json_prefix}"]
    if json_path.suffix != ".json":
        return [f"{game}: file {file} is not a JSON file"]
    if not (JSON_ROOT / json_path).is_file():
        return [f"{game}: file {file} does not exist under Json/"]
    unfilled = [field for field in ENTRY_DOWNLOADABLE_FIELDS if not entry.get(field)]
    if unfilled:
        return [f"{game}: no {', '.join(unfilled)}"]
    return []


def duplicate_games(entries):
    """Game names listed more than once in one metadata file."""
    counts = collections.Counter(entry.get("game") for entry in entries)
    return [f"{game}: listed {count} times" for game, count in counts.items() if game and count > 1]


def metadata_problems(path):
    """Every problem with one Pegasus metadata file."""
    platform_dir = path.parent
    json_prefix = platform_dir.relative_to(PEGASUS_ROOT).as_posix() + "/"
    header, entries = parse_metadata(path.read_text(encoding="utf-8"))
    problems = header_problems(header, platform_dir)
    for entry in entries:
        problems += entry_problems(entry, json_prefix)
    problems += duplicate_games(entries)
    if not entries:
        problems.append("no entries")
    return problems


def listed_files():
    """Every JSON path the metadata files point at, relative to Json/."""
    listed = set()
    for path in metadata_files():
        _, entries = parse_metadata(path.read_text(encoding="utf-8"))
        listed.update(entry.get("file") for entry in entries)
    return listed


@pytest.mark.parametrize(
    "metadata_file",
    metadata_files(),
    ids=lambda path: path.parent.relative_to(PEGASUS_ROOT).as_posix(),
)
def test_metadata_entries_hold_required_fields(metadata_file):
    """Each platform's entries hold the minimum and downloadable fields, pointing at real JSON."""
    problems = metadata_problems(metadata_file)
    assert not problems, "\n".join(problems)


def test_every_rom_json_has_a_metadata_entry():
    """A game JSON file no metadata entry points at never shows up in Pegasus."""
    listed = listed_files()
    unlisted = [
        path.relative_to(JSON_ROOT).as_posix()
        for path in sorted((JSON_ROOT / "Roms").rglob("*.json"))
        if path.stem == path.parent.name
        and path.relative_to(JSON_ROOT).as_posix() not in listed
    ]
    assert not unlisted, "\n".join(unlisted)


def test_parse_metadata_reads_header_and_entries():
    """Indented lines are the description's text, not fields, and blank blocks are not entries."""
    text = (
        "collection: Sony PSP\nlaunch: run {file.basename}\n\n\n"
        "game: Game (USA)\nfile: Roms/Sony/Sony PSP/Game (USA)/Game (USA).json\n"
        "description:\n  genre: not a field\n  .\n  More text.\nrelease: 2004\n\n\n"
    )
    header, entries = parse_metadata(text)
    assert header == {"collection": "Sony PSP", "launch": "run {file.basename}"}
    assert entries == [
        {
            "game": "Game (USA)",
            "file": "Roms/Sony/Sony PSP/Game (USA)/Game (USA).json",
            "description": "genre: not a field . More text.",
            "release": "2004",
        }
    ]


def test_header_problems_accepts_a_computer_store_collection():
    """Computer stores name their collection after the category and the store."""
    platform_dir = PEGASUS_ROOT / "Roms" / "Computer" / "Steam"
    assert not header_problems({"collection": "Computer - Steam", "launch": "x"}, platform_dir)


def test_header_problems_reports_a_wrong_collection():
    """The collection names the platform folder the file sits in."""
    platform_dir = PEGASUS_ROOT / "Roms" / "Sony" / "Sony PSP"
    assert header_problems({"collection": "Sony PS3"}, platform_dir) == [
        "collection is 'Sony PS3', not 'Sony PSP'",
        "no launch command",
    ]


def test_entry_problems_reports_missing_minimum_fields():
    """An entry with no file lacks the minimum."""
    assert entry_problems({"game": "Game (USA)"}, "Roms/Sony/Sony PSP/") == [
        "Game (USA): no file"
    ]


def test_entry_problems_reports_a_file_on_another_platform():
    """An entry points at JSON under its own platform."""
    entry = {"game": "Game (USA)", "file": "Roms/Sony/Sony PS3/Game (USA)/Game (USA).json"}
    assert entry_problems(entry, "Roms/Sony/Sony PSP/") == [
        (
            "Game (USA): file Roms/Sony/Sony PS3/Game (USA)/Game (USA).json"
            " is not under Roms/Sony/Sony PSP/"
        )
    ]


def test_entry_problems_reports_a_missing_json_file():
    """An entry's file must exist in the repository."""
    entry = {"game": "Nothing (USA)", "file": "Roms/Sony/Sony PSP/Nothing (USA)/Nothing (USA).json"}
    assert entry_problems(entry, "Roms/Sony/Sony PSP/") == [
        (
            "Nothing (USA): file Roms/Sony/Sony PSP/Nothing (USA)/Nothing (USA).json"
            " does not exist under Json/"
        )
    ]


def test_entry_problems_reports_unfilled_downloadable_fields():
    """An entry missing a downloadable field, or holding it empty, is fetched again every scan."""
    json_path = next(JSON_ROOT.glob("Roms/*/*/*/*.json"))
    platform = json_path.parent.parent.relative_to(JSON_ROOT).as_posix()
    entry = {
        "game": json_path.stem,
        "file": json_path.relative_to(JSON_ROOT).as_posix(),
        "developer": "Studio",
        "publisher": "",
        "genre": "Action",
        "release": "2004",
        "players": "1",
    }
    assert entry_problems(entry, platform + "/") == [
        f"{json_path.stem}: no publisher, description, x-co-op"
    ]


def test_entry_problems_accepts_a_complete_entry():
    """An entry with every minimum and downloadable field filled passes."""
    json_path = next(JSON_ROOT.glob("Roms/*/*/*/*.json"))
    platform = json_path.parent.parent.relative_to(JSON_ROOT).as_posix()
    entry = dict.fromkeys(ENTRY_DOWNLOADABLE_FIELDS, "x")
    entry |= {"game": json_path.stem, "file": json_path.relative_to(JSON_ROOT).as_posix()}
    assert not entry_problems(entry, platform + "/")


def test_duplicate_games_reports_a_repeated_game():
    """A game listed twice in one file shows up twice in Pegasus."""
    entries = [{"game": "Game (USA)"}, {"game": "Game (USA)"}, {"game": "Other (USA)"}]
    assert duplicate_games(entries) == ["Game (USA): listed 2 times"]
