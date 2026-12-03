"""Find Steam, its library folders, CS2's replays folder and the user's SteamID64 (D17).

Read-only: nothing here writes to Steam's folders. Every function that looks at the disk takes
its starting points as arguments, so tests can point it at a fake Steam install.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

CS2_REPLAYS_SUBPATH = Path(
    "steamapps", "common", "Counter-Strike Global Offensive", "game", "csgo", "replays"
)

type VdfNode = dict[str, str | VdfNode]


class VdfError(ValueError):
    pass


def parse_vdf(text: str) -> VdfNode:
    """Parse Valve's text KeyValues format (as in `libraryfolders.vdf`, `loginusers.vdf`).

    Keys are case-preserved; when a key repeats, the last value wins.
    """
    tokens = _vdf_tokens(text)
    root: VdfNode = {}
    stack: list[VdfNode] = [root]
    pending_key: str | None = None
    for tok, quoted in tokens:
        if not quoted and tok == "{":
            if pending_key is None:
                raise VdfError("'{' without a key")
            child: VdfNode = {}
            stack[-1][pending_key] = child
            stack.append(child)
            pending_key = None
        elif not quoted and tok == "}":
            if len(stack) == 1 or pending_key is not None:
                raise VdfError("unexpected '}'")
            stack.pop()
        elif pending_key is None:
            pending_key = tok
        else:
            stack[-1][pending_key] = tok
            pending_key = None
    if len(stack) != 1 or pending_key is not None:
        raise VdfError("unexpected end of file")
    return root


def _vdf_tokens(text: str) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif text.startswith("//", i):
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
        elif c in "{}":
            out.append((c, False))
            i += 1
        elif c == '"':
            i += 1
            buf: list[str] = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"'}.get(nxt, "\\" + nxt))
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            if i >= n:
                raise VdfError("unterminated string")
            out.append(("".join(buf), True))
            i += 1
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in '{}"':
                i += 1
            out.append((text[start:i], True))
    return out


def _get(node: VdfNode, key: str) -> str | VdfNode | None:
    """Case-insensitive lookup: Valve isn't consistent about key case."""
    if key in node:
        return node[key]
    lowered = key.lower()
    for k, v in node.items():
        if k.lower() == lowered:
            return v
    return None


# --- Steam root ----------------------------------------------------------------------------


def candidate_steam_roots(home: Path | None = None) -> list[Path]:
    """Places Steam is usually installed, most likely first. Not all of them exist."""
    home = home or Path.home()
    out: list[Path] = []
    if sys.platform == "win32":
        reg = _windows_registry_steam_path()
        if reg is not None:
            out.append(reg)
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
            base = os.environ.get(env)
            if base:
                out.append(Path(base) / "Steam")
    else:
        out += [
            home / ".local" / "share" / "Steam",
            home / ".steam" / "steam",
            home / ".steam" / "root",
            home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            home / "snap" / "steam" / "common" / ".local" / "share" / "Steam",
            home / "Library" / "Application Support" / "Steam",  # macOS, for completeness
        ]
    return out


def _windows_registry_steam_path() -> Path | None:
    if sys.platform != "win32":
        return None
    import winreg  # noqa: PLC0415 (Windows-only module)

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
    except OSError:
        return None
    return Path(str(value)) if value else None


def find_steam_root(candidates: list[Path] | None = None) -> Path | None:
    """The first candidate that looks like a Steam install (it has `steamapps`)."""
    seen: set[Path] = set()
    for c in candidates if candidates is not None else candidate_steam_roots():
        try:
            resolved = c.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if (c / "steamapps").is_dir():
            return c
    return None


# --- Libraries and replays -----------------------------------------------------------------


def library_folders(steam_root: Path) -> list[Path]:
    """Steam library folders, from `steamapps/libraryfolders.vdf`; always includes the root."""
    out = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        data = parse_vdf(vdf.read_text(encoding="utf-8", errors="replace"))
    except (OSError, VdfError):
        return out
    folders = _get(data, "libraryfolders")
    if not isinstance(folders, dict):
        return out
    for key, entry in folders.items():
        if not key.isdigit():  # e.g. "contentstatsid", "TimeNextStatsReport"
            continue
        # New format: {"0": {"path": "..."}}; old format: {"1": "D:\\SteamLibrary"}.
        raw = _get(entry, "path") if isinstance(entry, dict) else entry
        if isinstance(raw, str) and raw:
            p = Path(raw)
            if all(not _same_path(p, q) for q in out):
                out.append(p)
    return out


def _same_path(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return a == b


def find_replays_folders(steam_root: Path) -> list[Path]:
    """CS2 replays folders that exist, across all Steam libraries."""
    return [
        lib / CS2_REPLAYS_SUBPATH
        for lib in library_folders(steam_root)
        if (lib / CS2_REPLAYS_SUBPATH).is_dir()
    ]


# --- SteamID ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class SteamAccount:
    steamid: int
    account_name: str
    persona_name: str
    most_recent: bool


def steam_accounts(steam_root: Path) -> list[SteamAccount]:
    """Accounts that have signed in to this Steam install, from `config/loginusers.vdf`."""
    vdf = steam_root / "config" / "loginusers.vdf"
    try:
        data = parse_vdf(vdf.read_text(encoding="utf-8", errors="replace"))
    except (OSError, VdfError):
        return []
    users = _get(data, "users")
    if not isinstance(users, dict):
        return []
    out: list[SteamAccount] = []
    for key, info in users.items():
        if not key.isdigit() or not isinstance(info, dict):
            continue
        account, persona, recent = (
            _get(info, "AccountName"),
            _get(info, "PersonaName"),
            _get(info, "MostRecent"),
        )
        out.append(
            SteamAccount(
                steamid=int(key),
                account_name=account if isinstance(account, str) else "",
                persona_name=persona if isinstance(persona, str) else "",
                most_recent=recent == "1",
            )
        )
    return out


def detect_steamid(steam_root: Path) -> SteamAccount | None:
    """The most recently signed-in account, or the only one if there's just one."""
    accounts = steam_accounts(steam_root)
    recent = [a for a in accounts if a.most_recent]
    if len(recent) == 1:
        return recent[0]
    if len(accounts) == 1:
        return accounts[0]
    return None


# --- Everything at once ------------------------------------------------------------------


@dataclass
class SteamDetection:
    steam_root: Path | None = None
    libraries: list[Path] = field(default_factory=list[Path])
    replays_folders: list[Path] = field(default_factory=list[Path])
    accounts: list[SteamAccount] = field(default_factory=list[SteamAccount])
    account: SteamAccount | None = None


def detect(candidates: list[Path] | None = None) -> SteamDetection:
    root = find_steam_root(candidates)
    if root is None:
        return SteamDetection()
    return SteamDetection(
        steam_root=root,
        libraries=library_folders(root),
        replays_folders=find_replays_folders(root),
        accounts=steam_accounts(root),
        account=detect_steamid(root),
    )
