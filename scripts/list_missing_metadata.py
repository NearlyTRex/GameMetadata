"""List what keeps games from holding the metadata this repository requires.

This script owns the rules, and CI runs it through Tests/unit/scripts/test_list_missing_metadata.py,
which fails unless it reports nothing. The rules mirror JoyBox's Shared/joybox/config/keys.py:

- Pegasus/: JoyBox keeps only entries with its metadata_keys_minimum: game, file, and the platform,
  which comes from the file's collection header. Any entry missing one of its
  metadata_keys_downloadable is fetched again from GameFAQs and TheGamesDB on every scan, so those
  are required too. Every game JSON file under Json/Roms needs an entry.
  This repository also counts a developer or publisher of "Unknown", and TheGamesDB's stand-in for
  a description it does not have, as missing.
- Json/: every game file holds the minimum JoyBox needs to install and launch the game.

Asset paths are not checked: the assets live only on the machine that runs JoyBox.

Usage: python3 scripts/list_missing_metadata.py [--platform TEXT] [--field FIELD]
"""

import argparse
import collections
import json
import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PEGASUS_ROOT = REPO_ROOT / "Pegasus"
JSON_ROOT = REPO_ROOT / "Json"
METADATA_NAME = "metadata.pegasus.txt"

# What the report says when every rule holds
ALL_CLEAR = "Nothing missing"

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

REQUIRED_FIELDS = ENTRY_MINIMUM_KEYS + ENTRY_DOWNLOADABLE_FIELDS

# Fields that must name someone: a value of just "Unknown", in any case, counts as missing
NAMED_FIELDS = ("developer", "publisher")

# How the text begins that stands in for a description nobody has written
PLACEHOLDER_DESCRIPTION = "no overview is currently available"

# JoyBox's json_keys_general
GENERAL_KEYS = {
    "launch_name",
    "launch_file",
    "launch_dir",
    "transform_file",
    "key_file",
    "files",
    "dlc",
    "update",
    "extra",
    "dependencies",
}

# JoyBox's json_keys_store: the computer stores a game can come from
STORE_KEYS = {
    "amazon",
    "disc",
    "epic",
    "gog",
    "humble",
    "itchio",
    "legacy",
    "puppetcombo",
    "redcandle",
    "squareenix",
    "steam",
    "zoom",
}

# JoyBox's json_keys_store_appdata: a store entry needs at least one to find the game in the store
STORE_ID_KEYS = ("appid", "appname", "appurl")

# Lists of store items to skip, kept beside a store's game folders
IGNORES_NAME = "ignores.json"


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


def is_missing(entry, field):
    """Whether an entry lacks a field, holds it empty, or holds only a stand-in for a value."""
    value = (entry.get(field) or "").casefold()
    if field in NAMED_FIELDS:
        return value in ("", "unknown")
    if field == "description":
        return not value or value.startswith(PLACEHOLDER_DESCRIPTION)
    return not value


def missing_fields(entry):
    """The required fields an entry does not fill."""
    return [field for field in REQUIRED_FIELDS if is_missing(entry, field)]


def file_field_problems(file, json_prefix):
    """What is wrong with the JSON path an entry points at, given where its JSON files must live."""
    json_path = pathlib.PurePosixPath(file)
    if not file.startswith(json_prefix):
        return [f"file {file} is not under {json_prefix}"]
    if json_path.suffix != ".json":
        return [f"file {file} is not a JSON file"]
    if not (JSON_ROOT / json_path).is_file():
        return [f"file {file} does not exist under Json/"]
    return []


def entry_problems(entry, json_prefix):
    """Every problem with one entry, each prefixed with its game."""
    problems = []
    if missing := missing_fields(entry):
        problems.append(f"no {', '.join(missing)}")
    if entry.get("file"):
        problems += file_field_problems(entry["file"], json_prefix)
    return [f"{entry.get('game') or '<no game>'}: {problem}" for problem in problems]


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


def unlisted_games():
    """Every game JSON file no metadata entry points at, which so never shows up in Pegasus."""
    listed = listed_files()
    return [
        relative
        for path in sorted((JSON_ROOT / "Roms").rglob("*.json"))
        if path.stem == path.parent.name
        and (relative := path.relative_to(JSON_ROOT).as_posix()) not in listed
    ]


def platform_dirs():
    """Each Json/<supercategory>/<category>/<subcategory> directory, one per platform."""
    return sorted(path for path in JSON_ROOT.glob("*/*/*") if path.is_dir())


def is_filled(value):
    """Whether a JSON value is present and not empty, as JoyBox reads it."""
    return value not in (None, "", [], {})


def store_problems(store, entry):
    """What is missing from one store entry of a game JSON file."""
    if not isinstance(entry, dict):
        return [f"{store} is a {type(entry).__name__}, not an object"]
    problems = []
    if not is_filled(entry.get("name")):
        problems.append(f"{store} has no name")
    if not any(is_filled(entry.get(key)) for key in STORE_ID_KEYS):
        problems.append(f"{store} has none of {', '.join(STORE_ID_KEYS)}")
    return problems


def files_problems(files):
    """What is wrong with a game JSON file's files list."""
    if not isinstance(files, list):
        return [f"files is a {type(files).__name__}, not a list"]
    if not all(isinstance(name, str) and name for name in files):
        return ["files holds an entry that is not a non-empty string"]
    return []


def game_problems(path, data):
    """What keeps one game JSON file from holding the minimum fields."""
    if path.stem != path.parent.name:
        return [f"named {path.name}, but its folder is {path.parent.name}"]
    if not isinstance(data, dict):
        return [f"holds a {type(data).__name__}, not an object"]
    problems = [f"unknown key {key}" for key in sorted(set(data) - GENERAL_KEYS - STORE_KEYS)]
    stores = sorted(set(data) & STORE_KEYS)
    for store in stores:
        problems += store_problems(store, data[store])
    if "files" in data:
        problems += files_problems(data["files"])
    if not stores and not is_filled(data.get("files")):
        problems.append("no files and no store entry")
    return problems


def ignores_problems(data):
    """What is wrong with a store's ignores.json, which maps store ids to item names."""
    if not isinstance(data, dict):
        return [f"holds a {type(data).__name__}, not an object"]
    return [
        f"{key!r} has no name"
        for key, value in data.items()
        if not (isinstance(value, str) and value)
    ]


def file_problems(path):
    """Every problem with one JSON file, each prefixed with its path under Json/."""
    relative = path.relative_to(JSON_ROOT)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return [f"{relative}: does not parse: {error}"]
    if path.name == IGNORES_NAME:
        found = ignores_problems(data)
    else:
        found = game_problems(path, data)
    return [f"{relative}: {problem}" for problem in found]


def stray_files():
    """Every JSON file above the platform level, where JoyBox would never read it."""
    return [
        path.relative_to(JSON_ROOT).as_posix()
        for path in sorted(JSON_ROOT.rglob("*.json"))
        if len(path.relative_to(JSON_ROOT).parts) < 5 and path.name != IGNORES_NAME
    ]


def json_problems():
    """Every problem with the files under Json/, each prefixed with its path there."""
    problems = [f"{relative}: not in a platform folder" for relative in stray_files()]
    for platform_dir in platform_dirs():
        paths = sorted(platform_dir.rglob("*.json"))
        if not paths:
            problems.append(f"{platform_dir.relative_to(JSON_ROOT).as_posix()}: no JSON files")
        problems += [problem for path in paths for problem in file_problems(path)]
    return problems


def section(title, lines):
    """A titled block of indented lines, or nothing when there are no lines."""
    return [f"{title} ({len(lines)})", *(f"  {line}" for line in lines), ""] if lines else []


def on_platform(problems, wanted):
    """The problems whose path starts with a platform folder that contains wanted, in any case."""
    return [
        problem
        for problem in problems
        if wanted.casefold() in "/".join(problem.split("/")[:3]).casefold()
    ]


def report(platform="", field=None):
    """The report's lines, for platforms containing platform and, if given, one missing field."""
    lines = []
    totals = collections.Counter()
    for path in metadata_files():
        name = path.parent.relative_to(PEGASUS_ROOT).as_posix()
        if platform.casefold() not in name.casefold():
            continue
        _, entries = parse_metadata(path.read_text(encoding="utf-8"))
        if field:
            entries = [entry for entry in entries if field in missing_fields(entry)]
            problems = [
                f"{entry.get('game') or '<no game>'}: no {', '.join(missing_fields(entry))}"
                for entry in entries
            ]
        else:
            problems = metadata_problems(path)
        totals.update(name for entry in entries for name in missing_fields(entry))
        lines += section(name, problems)
    if not field:
        lines += section("No Pegasus entry", on_platform(unlisted_games(), platform))
        lines += section("JSON problems", on_platform(json_problems(), platform))
    counts = [f"{name}: {totals[name]}" for name in REQUIRED_FIELDS if totals[name]]
    lines += section("Missing by field", counts)
    return lines[:-1] or [ALL_CLEAR]


def main(argv=None):
    """Print the report for the command line's filters."""
    parser = argparse.ArgumentParser(description="List games missing required metadata.")
    parser.add_argument(
        "--platform", default="", help="only platforms containing this text, such as Steam"
    )
    parser.add_argument(
        "--field", choices=REQUIRED_FIELDS, help="only Pegasus entries missing this field"
    )
    args = parser.parse_args(argv)
    # Finding no data at all must not pass for finding no problems
    if not metadata_files() or not platform_dirs():
        parser.error(f"no metadata found under {REPO_ROOT}")
    print("\n".join(report(args.platform, args.field)))


if __name__ == "__main__":
    main()
