"""Every game JSON file under Json/ holds the minimum JoyBox needs to install and launch the game.

The key names mirror JoyBox's Shared/joybox/config/keys.py. Asset paths are not checked: the assets
live only on the machine that runs JoyBox.
"""

import json
import pathlib

import pytest

JSON_ROOT = pathlib.Path(__file__).resolve().parents[3] / "Json"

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


@pytest.mark.parametrize(
    "platform_dir",
    platform_dirs(),
    ids=lambda path: path.relative_to(JSON_ROOT).as_posix(),
)
def test_game_json_files_hold_minimum_fields(platform_dir):
    """Each platform's game JSON files hold the fields JoyBox needs."""
    paths = sorted(platform_dir.rglob("*.json"))
    problems = [problem for path in paths for problem in file_problems(path)]
    assert paths, f"{platform_dir.name} holds no JSON files"
    assert not problems, "\n".join(problems)


def test_every_json_file_sits_in_a_platform():
    """No JSON file sits above the platform level, where JoyBox would never read it."""
    stray = [
        path.relative_to(JSON_ROOT).as_posix()
        for path in JSON_ROOT.rglob("*.json")
        if len(path.relative_to(JSON_ROOT).parts) < 5 and path.name != IGNORES_NAME
    ]
    assert not stray, "\n".join(stray)


def test_game_problems_reports_a_misnamed_file():
    """A game file must be named after its folder."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Other (USA).json")
    assert game_problems(path, {"files": ["a.iso"]}) == [
        "named Other (USA).json, but its folder is Game (USA)"
    ]


def test_game_problems_reports_an_empty_game():
    """A game file with neither files nor a store entry lacks the minimum."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Game (USA).json")
    assert game_problems(path, {}) == ["no files and no store entry"]


def test_game_problems_reports_store_gaps_and_unknown_keys():
    """A store entry needs a name and an id, and every key must be one JoyBox knows."""
    path = pathlib.Path("Roms/Computer/Itchio/G/Game (USA)/Game (USA).json")
    data = {"itchio": {"buildid": "1.0"}, "launchfile": "a.exe"}
    assert game_problems(path, data) == [
        "unknown key launchfile",
        "itchio has no name",
        "itchio has none of appid, appname, appurl",
    ]


def test_game_problems_accepts_a_store_game_without_files():
    """A store game needs no files list: JoyBox fetches its files from the store."""
    path = pathlib.Path("Roms/Computer/Epic Games/G/Game (USA)/Game (USA).json")
    assert not game_problems(path, {"epic": {"appname": "abc", "name": "Game"}})


def test_game_problems_reports_a_malformed_files_list():
    """The files list holds non-empty file names."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Game (USA).json")
    assert game_problems(path, {"files": ["a.iso", ""]}) == [
        "files holds an entry that is not a non-empty string"
    ]


def test_ignores_problems_reports_an_unnamed_item():
    """Every ignored store item carries the name it is listed under."""
    assert ignores_problems({"123": "Soundtrack", "456": ""}) == ["'456' has no name"]
