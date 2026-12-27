"""The gate on the repository's metadata: the script that lists what is missing must list nothing.

The rest of the tests hold the script to its rules, so an empty list can be trusted.
"""

import importlib.util
import json
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[3] / "scripts" / "list_missing_metadata.py"
SPEC = importlib.util.spec_from_file_location("list_missing_metadata", SCRIPT)
lister = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lister)

PLATFORM = "Roms/Sony/Sony PSP"


def test_repository_is_missing_no_metadata(capsys):
    """Every game in the repository holds the metadata JoyBox needs."""
    lister.main([])
    output = capsys.readouterr().out
    assert output == f"{lister.ALL_CLEAR}\n", output


@pytest.fixture(name="collection")
def fixture_collection(tmp_path, monkeypatch):
    """A collection with a complete game, one lacking fields, and one with no Pegasus entry."""
    for name, data in (("Full", {"files": ["a"]}), ("Bare", {"files": ["b"]}), ("Lost", {})):
        path = tmp_path / "Json" / PLATFORM / name / f"{name}.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    filled = "".join(f"{field}: x\n" for field in lister.REQUIRED_FIELDS[2:])
    metadata = tmp_path / "Pegasus" / PLATFORM / "metadata.pegasus.txt"
    metadata.parent.mkdir(parents=True)
    metadata.write_text(
        "collection: Sony PSP\nlaunch: x\n\n"
        f"game: Full\nfile: {PLATFORM}/Full/Full.json\n{filled}\n"
        f"game: Bare\nfile: {PLATFORM}/Bare/Bare.json\n{filled.replace('genre: x', 'genre:')}",
        encoding="utf-8",
    )
    monkeypatch.setattr(lister, "PEGASUS_ROOT", tmp_path / "Pegasus")
    monkeypatch.setattr(lister, "JSON_ROOT", tmp_path / "Json")


@pytest.mark.usefixtures("collection")
def test_report_lists_every_kind_of_gap():
    """Unfilled fields, games with no entry, and JSON problems each get a section."""
    assert lister.report() == [
        f"{PLATFORM} (1)",
        "  Bare: no genre",
        "",
        "No Pegasus entry (1)",
        f"  {PLATFORM}/Lost/Lost.json",
        "",
        "JSON problems (1)",
        f"  {PLATFORM}/Lost/Lost.json: no files and no store entry",
        "",
        "Missing by field (1)",
        "  genre: 1",
    ]


@pytest.mark.usefixtures("collection")
def test_report_filters_by_platform():
    """A platform filter ignores case and drops everything on other platforms."""
    assert lister.report(platform="sony psp") == lister.report()
    assert lister.report(platform="Steam") == [lister.ALL_CLEAR]


@pytest.mark.usefixtures("collection")
def test_main_filters_by_field(capsys):
    """A field filter lists only the entries lacking that field."""
    lister.main(["--field", "genre"])
    assert capsys.readouterr().out == (
        f"{PLATFORM} (1)\n  Bare: no genre\n\nMissing by field (1)\n  genre: 1\n"
    )
    lister.main(["--field", "players"])
    assert capsys.readouterr().out == f"{lister.ALL_CLEAR}\n"


def test_on_platform_ignores_game_names():
    """A filter matches the platform folder, not a game that happens to share its name."""
    problems = ["Roms/Sony/Sony PSP/SteamWorld/SteamWorld.json", "Roms/Computer/Steam/A/A.json"]
    assert lister.on_platform(problems, "steam") == ["Roms/Computer/Steam/A/A.json"]


@pytest.mark.usefixtures("collection")
def test_json_problems_reports_stray_files_and_empty_platforms():
    """JSON above the platform level is never read, and a platform folder holds some."""
    (lister.JSON_ROOT / "Roms" / "Sony" / "stray.json").write_text("{}", encoding="utf-8")
    (lister.JSON_ROOT / "Roms" / "Sony" / "Sony PS3").mkdir()
    assert lister.json_problems() == [
        "Roms/Sony/stray.json: not in a platform folder",
        "Roms/Sony/Sony PS3: no JSON files",
        f"{PLATFORM}/Lost/Lost.json: no files and no store entry",
    ]


def test_main_refuses_a_repository_with_no_metadata(tmp_path, monkeypatch, capsys):
    """Finding no metadata files is an error, not a clean report."""
    monkeypatch.setattr(lister, "PEGASUS_ROOT", tmp_path)
    with pytest.raises(SystemExit, match="2"):
        lister.main([])
    assert "no metadata found" in capsys.readouterr().err


def test_parse_metadata_reads_header_and_entries():
    """Indented lines are the description's text, not fields, and blank blocks are not entries."""
    text = (
        "collection: Sony PSP\nlaunch: run {file.basename}\n\n\n"
        "game: Game (USA)\nfile: Roms/Sony/Sony PSP/Game (USA)/Game (USA).json\n"
        "description:\n  genre: not a field\n  .\n  More text.\nrelease: 2004\n\n\n"
    )
    header, entries = lister.parse_metadata(text)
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
    platform_dir = lister.PEGASUS_ROOT / "Roms" / "Computer" / "Steam"
    header = {"collection": "Computer - Steam", "launch": "x"}
    assert not lister.header_problems(header, platform_dir)


def test_header_problems_reports_a_wrong_collection():
    """The collection names the platform folder the file sits in."""
    platform_dir = lister.PEGASUS_ROOT / "Roms" / "Sony" / "Sony PSP"
    assert lister.header_problems({"collection": "Sony PS3"}, platform_dir) == [
        "collection is 'Sony PS3', not 'Sony PSP'",
        "no launch command",
    ]


def test_entry_problems_reports_missing_minimum_fields():
    """An entry with no file lacks the minimum."""
    entry = dict.fromkeys(lister.ENTRY_DOWNLOADABLE_FIELDS, "x") | {"game": "Game (USA)"}
    assert lister.entry_problems(entry, "Roms/Sony/Sony PSP/") == ["Game (USA): no file"]


def test_entry_problems_reports_a_file_on_another_platform():
    """An entry points at JSON under its own platform."""
    entry = dict.fromkeys(lister.ENTRY_DOWNLOADABLE_FIELDS, "x")
    entry |= {"game": "Game (USA)", "file": "Roms/Sony/Sony PS3/Game (USA)/Game (USA).json"}
    assert lister.entry_problems(entry, "Roms/Sony/Sony PSP/") == [
        (
            "Game (USA): file Roms/Sony/Sony PS3/Game (USA)/Game (USA).json"
            " is not under Roms/Sony/Sony PSP/"
        )
    ]


def test_entry_problems_reports_a_missing_json_file():
    """An entry's file must exist in the repository."""
    entry = dict.fromkeys(lister.ENTRY_DOWNLOADABLE_FIELDS, "x")
    entry["game"] = "Nothing (USA)"
    entry["file"] = "Roms/Sony/Sony PSP/Nothing (USA)/Nothing (USA).json"
    assert lister.entry_problems(entry, "Roms/Sony/Sony PSP/") == [
        (
            "Nothing (USA): file Roms/Sony/Sony PSP/Nothing (USA)/Nothing (USA).json"
            " does not exist under Json/"
        )
    ]


def test_entry_problems_reports_unfilled_downloadable_fields():
    """An entry missing a downloadable field, or holding it empty, is fetched again every scan."""
    json_path = next(lister.JSON_ROOT.glob("Roms/*/*/*/*.json"))
    platform = json_path.parent.parent.relative_to(lister.JSON_ROOT).as_posix()
    entry = {
        "game": json_path.stem,
        "file": json_path.relative_to(lister.JSON_ROOT).as_posix(),
        "developer": "Studio",
        "publisher": "",
        "genre": "Action",
        "release": "2004",
        "players": "1",
    }
    assert lister.entry_problems(entry, platform + "/") == [
        f"{json_path.stem}: no publisher, description, x-co-op"
    ]


def test_entry_problems_accepts_a_complete_entry():
    """An entry with every minimum and downloadable field filled passes."""
    json_path = next(lister.JSON_ROOT.glob("Roms/*/*/*/*.json"))
    platform = json_path.parent.parent.relative_to(lister.JSON_ROOT).as_posix()
    entry = dict.fromkeys(lister.ENTRY_DOWNLOADABLE_FIELDS, "x")
    entry |= {"game": json_path.stem, "file": json_path.relative_to(lister.JSON_ROOT).as_posix()}
    assert not lister.entry_problems(entry, platform + "/")


def test_missing_fields_counts_an_unknown_developer_or_publisher():
    """Unknown names nobody, whatever its case, but is allowed in the other fields."""
    entry = dict.fromkeys(lister.REQUIRED_FIELDS, "Unknown") | {"publisher": "unknown"}
    assert lister.missing_fields(entry) == ["developer", "publisher"]


def test_missing_fields_accepts_a_studio_with_unknown_in_its_name():
    """Unknown Worlds Entertainment is a real studio."""
    entry = dict.fromkeys(lister.REQUIRED_FIELDS, "Unknown Worlds Entertainment")
    assert not lister.missing_fields(entry)


def test_missing_fields_counts_a_placeholder_description():
    """TheGamesDB's stand-in text describes nothing."""
    text = "No overview is currently available for this title, please feel free to add one."
    entry = dict.fromkeys(lister.REQUIRED_FIELDS, "x") | {"description": text}
    assert lister.missing_fields(entry) == ["description"]


def test_duplicate_games_reports_a_repeated_game():
    """A game listed twice in one file shows up twice in Pegasus."""
    entries = [{"game": "Game (USA)"}, {"game": "Game (USA)"}, {"game": "Other (USA)"}]
    assert lister.duplicate_games(entries) == ["Game (USA): listed 2 times"]


def test_game_problems_reports_a_misnamed_file():
    """A game file must be named after its folder."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Other (USA).json")
    assert lister.game_problems(path, {"files": ["a.iso"]}) == [
        "named Other (USA).json, but its folder is Game (USA)"
    ]


def test_game_problems_reports_an_empty_game():
    """A game file with neither files nor a store entry lacks the minimum."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Game (USA).json")
    assert lister.game_problems(path, {}) == ["no files and no store entry"]


def test_game_problems_reports_store_gaps_and_unknown_keys():
    """A store entry needs a name and an id, and every key must be one JoyBox knows."""
    path = pathlib.Path("Roms/Computer/Itchio/G/Game (USA)/Game (USA).json")
    data = {"itchio": {"buildid": "1.0"}, "launchfile": "a.exe"}
    assert lister.game_problems(path, data) == [
        "unknown key launchfile",
        "itchio has no name",
        "itchio has none of appid, appname, appurl",
    ]


def test_game_problems_accepts_a_store_game_without_files():
    """A store game needs no files list: JoyBox fetches its files from the store."""
    path = pathlib.Path("Roms/Computer/Epic Games/G/Game (USA)/Game (USA).json")
    assert not lister.game_problems(path, {"epic": {"appname": "abc", "name": "Game"}})


def test_game_problems_reports_a_malformed_files_list():
    """The files list holds non-empty file names."""
    path = pathlib.Path("Roms/Sony/Sony PSP/Game (USA)/Game (USA).json")
    assert lister.game_problems(path, {"files": ["a.iso", ""]}) == [
        "files holds an entry that is not a non-empty string"
    ]


def test_ignores_problems_reports_an_unnamed_item():
    """Every ignored store item carries the name it is listed under."""
    assert lister.ignores_problems({"123": "Soundtrack", "456": ""}) == ["'456' has no name"]
