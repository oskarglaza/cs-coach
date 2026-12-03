from pathlib import Path

import pytest

from cs_coach import steam

LIBRARYFOLDERS = r"""
"libraryfolders"
{
	"0"
	{
		"path"		"{root}"
		"label"		""
		"apps"
		{
			"228980"		"0"
		}
	}
	"1"
	{
		"path"		"{lib2}"
		"apps"
		{
			"730"		"40000000000"
		}
	}
}
"""

LOGINUSERS = """
"users"
{
	"76561198000000001"
	{
		"AccountName"		"alt_account"
		"PersonaName"		"Alt"
		"MostRecent"		"0"
	}
	"76561198000000002"
	{
		"AccountName"		"main_account"
		"PersonaName"		"Player \\"One\\""
		"mostrecent"		"1"
	}
}
"""


def make_steam(tmp_path: Path, *, with_replays_in_lib2: bool = True) -> tuple[Path, Path]:
    root = tmp_path / "Steam"
    lib2 = tmp_path / "Games" / "SteamLibrary"
    (root / "steamapps").mkdir(parents=True)
    (root / "config").mkdir()
    (lib2 / "steamapps").mkdir(parents=True)
    vdf = LIBRARYFOLDERS.replace("{root}", str(root).replace("\\", "\\\\")).replace(
        "{lib2}", str(lib2).replace("\\", "\\\\")
    )
    (root / "steamapps" / "libraryfolders.vdf").write_text(vdf, encoding="utf-8")
    (root / "config" / "loginusers.vdf").write_text(LOGINUSERS, encoding="utf-8")
    if with_replays_in_lib2:
        (lib2 / steam.CS2_REPLAYS_SUBPATH).mkdir(parents=True)
    return root, lib2


def test_parse_vdf_nested_comments_and_escapes() -> None:
    text = '// comment\n"a" { "b" "1" // trailing\n "c" { "d" "x\\\\y" } }'
    assert steam.parse_vdf(text) == {"a": {"b": "1", "c": {"d": "x\\y"}}}


@pytest.mark.parametrize("bad", ['"a" {', '"a" }', "}", '"a" "b', '"a"'])
def test_parse_vdf_rejects_broken_files(bad: str) -> None:
    with pytest.raises(steam.VdfError):
        steam.parse_vdf(bad)


def test_find_steam_root_skips_missing_candidates(tmp_path: Path) -> None:
    root, _ = make_steam(tmp_path)
    assert steam.find_steam_root([tmp_path / "nope", root]) == root
    assert steam.find_steam_root([tmp_path / "nope"]) is None


def test_library_folders_and_replays(tmp_path: Path) -> None:
    root, lib2 = make_steam(tmp_path)
    libs = steam.library_folders(root)
    assert libs[0] == root
    assert [p.resolve() for p in libs] == [root.resolve(), lib2.resolve()]
    assert steam.find_replays_folders(root) == [lib2 / steam.CS2_REPLAYS_SUBPATH]


def test_library_folders_old_format(tmp_path: Path) -> None:
    root = tmp_path / "Steam"
    (root / "steamapps").mkdir(parents=True)
    lib = tmp_path / "Old"
    (root / "steamapps" / "libraryfolders.vdf").write_text(
        f'"LibraryFolders" {{ "TimeNextStatsReport" "1" "1" "{lib.as_posix()}" }}',
        encoding="utf-8",
    )
    libs = steam.library_folders(root)
    assert lib in libs
    assert Path("1") not in libs


def test_library_folders_missing_file_returns_root(tmp_path: Path) -> None:
    root = tmp_path / "Steam"
    (root / "steamapps").mkdir(parents=True)
    assert steam.library_folders(root) == [root]


def test_detect_steamid_prefers_most_recent(tmp_path: Path) -> None:
    root, _ = make_steam(tmp_path)
    account = steam.detect_steamid(root)
    assert account is not None
    assert account.steamid == 76561198000000002
    assert account.persona_name == 'Player "One"'


def test_detect_steamid_ambiguous_returns_none(tmp_path: Path) -> None:
    root, _ = make_steam(tmp_path)
    (root / "config" / "loginusers.vdf").write_text(
        LOGINUSERS.replace('"mostrecent"\t\t"1"', '"mostrecent"\t\t"0"'), encoding="utf-8"
    )
    assert steam.detect_steamid(root) is None
    assert len(steam.steam_accounts(root)) == 2


def test_detect_everything(tmp_path: Path) -> None:
    root, lib2 = make_steam(tmp_path)
    d = steam.detect([root])
    assert d.steam_root == root
    assert d.replays_folders == [lib2 / steam.CS2_REPLAYS_SUBPATH]
    assert d.account is not None and d.account.steamid == 76561198000000002


def test_detect_nothing(tmp_path: Path) -> None:
    d = steam.detect([tmp_path / "nope"])
    assert d.steam_root is None and d.replays_folders == [] and d.account is None


def test_candidate_roots_linux_includes_flatpak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steam.sys, "platform", "linux")
    roots = steam.candidate_steam_roots(tmp_path)
    assert tmp_path / ".local" / "share" / "Steam" in roots
    assert any("com.valvesoftware.Steam" in str(r) for r in roots)
