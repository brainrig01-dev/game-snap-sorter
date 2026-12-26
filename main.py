"""GameSnap Sorter

同じフォルダにあるゲームキャプチャを仕分けて、すぐ終了する。
常駐せず、画面も出さない。ダブルクリック起動を想定している。

- NVIDIA / Windows のファイル名から、日付または Screenshot より前をゲーム名にする
- ゲーム名が取れないファイル（日付と数字だけ、など）は更新日時の YYYY-MM へ入れる
- このスクリプト自身と、すでにサブフォルダへ入っているファイルは動かさない
"""

from __future__ import annotations

import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

MEDIA_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mkv", ".avi"}

# 区切りとしての Screenshot、または YYYY-MM-DD / YYYY_MM_DD / YYYY.MM.DD。
# 先に出現したほうでゲーム名を切る（Screenshot は日付より前にある）。
_SPLIT_RE = re.compile(
    r"(?i)(?:^|[\s._\-])screenshot(?=$|[\s._\-])"
    r"|"
    r"(?<!\d)\d{4}[._-]\d{1,2}[._-]\d{1,2}(?!\d)"
)
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_TRIM = " ._-　\t"


def app_dir() -> Path:
    """仕分け対象にするフォルダ。exe 化しても、その実行ファイルの場所を使う。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def self_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return Path(__file__).resolve()


def sanitize_folder_name(name: str) -> str:
    name = _INVALID_CHARS.sub("", name)
    name = re.sub(r"\s+", " ", name).strip(_TRIM)
    if not name:
        return ""
    # Windows は末尾のドットと空白をフォルダ名に残さない。
    name = name.rstrip(". ")
    if not name:
        return ""
    if name.upper().split(".", 1)[0] in _RESERVED_NAMES:
        name = f"{name}_"
    if len(name) > 80:
        name = name[:80].rstrip(". ")
    return name


def extract_game_name(stem: str) -> str | None:
    """日付や Screenshot より前をゲーム名として返す。取れなければ None。"""
    match = _SPLIT_RE.search(stem)
    if match is None:
        return None
    prefix = stem[: match.start()].strip(_TRIM)
    if not prefix or not any(ch.isalpha() for ch in prefix):
        return None
    cleaned = sanitize_folder_name(prefix)
    return cleaned or None


def month_folder_name(path: Path) -> str:
    modified = datetime.fromtimestamp(path.stat().st_mtime)
    return modified.strftime("%Y-%m")


def unique_destination(folder: Path, source: Path) -> Path:
    candidate = folder / source.name
    if not candidate.exists():
        return candidate
    index = 1
    while True:
        candidate = folder / f"{source.stem} ({index}){source.suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def sort_captures(folder: Path) -> tuple[Counter[str], int]:
    """直下の画像・動画だけを移動する。戻り値は (フォルダ別件数, 失敗件数)。"""
    me = self_path()
    counts: Counter[str] = Counter()
    failed = 0

    files = [path for path in folder.iterdir() if path.is_file() and not path.is_symlink()]
    for path in files:
        if path.suffix.lower() not in MEDIA_EXTENSIONS:
            continue
        try:
            if path.resolve() == me:
                continue
        except OSError:
            failed += 1
            print(f"失敗: {path.name}（場所を確認できません）")
            continue

        game = extract_game_name(path.stem)
        dest_dir: Path | None = None
        try:
            label = game if game else month_folder_name(path)
            dest_dir = folder / label
            dest_dir.mkdir(exist_ok=True)
            shutil.move(path, unique_destination(dest_dir, path))
        except OSError as exc:
            failed += 1
            print(f"失敗: {path.name}（{exc}）")
            if dest_dir is not None:
                try:
                    if dest_dir.exists() and not any(dest_dir.iterdir()):
                        dest_dir.rmdir()
                except OSError:
                    pass
            continue
        counts[label] += 1

    return counts, failed


def main() -> None:
    counts, failed = sort_captures(app_dir())
    total = sum(counts.values())
    if total == 0 and failed == 0:
        print("GameSnap Sorter: 仕分け対象はありませんでした。")
        return

    print(f"GameSnap Sorter: {total} 件を仕分けました。")
    for label, count in counts.items():
        print(f"  {label}: {count}")
    if failed:
        print(f"失敗: {failed} 件")


if __name__ == "__main__":
    main()
