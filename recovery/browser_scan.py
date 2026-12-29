"""On-demand local scans. Only temporary history copies and file metadata."""
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from core.browser_detect import _chromium_family_roots
from core.recovery.sqlite_carver import CarveError, carve_database


def profiles():
    found = {}
    for browser, root in _chromium_family_roots().items():
        if browser not in ("Chrome", "Edge"):
            continue
        try:
            root = root.resolve()
            for folder in root.iterdir():
                if (re.fullmatch(r"Default|Profile [0-9]+", folder.name)
                        and folder.is_dir() and folder.resolve() == folder):
                    found[f"{browser} / {folder.name}"] = folder
        except OSError:
            continue
    return found


def safe_file(folder, path):
    return path.is_file() and path.resolve() == path and path.is_relative_to(folder)


def history(folder, warnings):
    source = folder / "History"
    wal = folder / "History-wal"
    if not safe_file(folder, source):
        warnings.append("History database unavailable. Only file metadata was scanned.")
        return []
    with TemporaryDirectory(prefix="dfs_history_") as tmp:
        db = Path(tmp) / "History"
        log = None
        before = source.stat()
        shutil.copyfile(source, db)
        if safe_file(folder, wal) and wal.stat().st_size:
            log = Path(tmp) / "History-wal"
            snapshot = wal.stat()
            shutil.copyfile(wal, log)
            if wal.stat().st_mtime_ns != snapshot.st_mtime_ns:
                warnings.append("Transaction log changed during capture. Close the browser and repeat.")
        if source.stat().st_mtime_ns != before.st_mtime_ns:
            warnings.append("History changed during capture. Close the browser and repeat.")
        journal = folder / "History-journal"
        rollback = None
        if safe_file(folder, journal):
            rollback = Path(tmp) / "rollback.bin"
            shutil.copyfile(journal, rollback)
        result = carve_database(db, log, journal_path=rollback)
        warnings.extend(result.warnings)
        if result.stats.get("truncated"):
            warnings.append("Recovery reached a scan limit. Results are incomplete.")
        rows = []
        for rec in result.records:
            if rec.kind != "history" or rec.browser != "chromium":
                continue
            if len(rows) == 10000:
                warnings.append("Showing the first 10,000 history candidates.")
                break
            rows.append(dict(url=rec.primary, title=rec.secondary, time=rec.event_time,
                             source=rec.source, status=rec.status, confidence=rec.confidence))
        return rows


def inventory(folder, warnings):
    files = []
    locations = [
        ("Log", ".", r"History-(wal|journal)|LOG(?:\.old)?|chrome_debug\.log"),
        ("Log", "Local Storage/leveldb", r"LOG(?:\.old)?"),
        ("Log", "Session Storage", r"LOG(?:\.old)?"),
        ("Cache", "Cache", r"data_\d+|f_[a-f0-9]+|[a-f0-9]{16}_[0-9s]"),
        ("Cache", "Cache/Cache_Data", r"data_\d+|f_[a-f0-9]+|[a-f0-9]{16}_[0-9s]"),
    ]
    for kind, relative, pattern in locations:
        directory = folder / relative
        try:
            if not directory.is_dir() or directory.resolve() != directory:
                continue
            for path in directory.iterdir():
                if not re.fullmatch(pattern, path.name, re.I) or not safe_file(folder, path):
                    continue
                stat = path.stat()
                files.append(dict(kind=kind, name=path.relative_to(folder).as_posix(),
                                  size=stat.st_size, modified=datetime.fromtimestamp(stat.st_mtime, timezone.utc)))
                if len(files) >= 20000:
                    warnings.append("File inventory limited to 20,000 entries.")
                    return files
        except OSError:
            warnings.append(f"Could not read all entries in {relative}.")
    return files


def scan(folder):
    warnings = []
    try:
        rows = history(folder, warnings)
    except (CarveError, OSError, sqlite3.Error):
        rows = []
        warnings.append("History could not be read. Close the selected browser and retry.")
    return dict(history=rows, files=inventory(folder, warnings), warnings=warnings,
                scanned=datetime.now(timezone.utc))
