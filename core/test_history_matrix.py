"""History regression matrix. All URLs and visits are generated in temporary files."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.recovery.sqlite_carver import CarveError, carve_database

# Layouts from blank Chrome 159.0.8154.113, Edge 159.0.4402.78 and Firefox 158.0.
CHROMIUM = """CREATE TABLE urls(
    id INTEGER PRIMARY KEY AUTOINCREMENT, url LONGVARCHAR, title LONGVARCHAR,
    visit_count INTEGER DEFAULT 0 NOT NULL, typed_count INTEGER DEFAULT 0 NOT NULL,
    last_visit_time INTEGER NOT NULL, hidden INTEGER DEFAULT 0 NOT NULL)"""
FIREFOX = """CREATE TABLE moz_places(
    id INTEGER PRIMARY KEY, url LONGVARCHAR, title LONGVARCHAR, rev_host LONGVARCHAR,
    visit_count INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0 NOT NULL,
    typed INTEGER DEFAULT 0 NOT NULL, frecency INTEGER DEFAULT -1 NOT NULL,
    last_visit_date INTEGER, guid TEXT, foreign_count INTEGER DEFAULT 0 NOT NULL,
    url_hash INTEGER DEFAULT 0 NOT NULL, description TEXT, preview_image_url TEXT,
    site_name TEXT, origin_id INTEGER REFERENCES moz_origins(id),
    recalc_frecency INTEGER NOT NULL DEFAULT 0, alt_frecency INTEGER,
    recalc_alt_frecency INTEGER NOT NULL DEFAULT 0)"""
# Chromium 49.0.2623.112 predates removal of favicon_id. Releases 80 and 120
# share the seven-column CHROMIUM layout with the two current builds above.
LEGACY = CHROMIUM.replace(" AUTOINCREMENT", "").replace(
    "hidden INTEGER DEFAULT 0 NOT NULL)",
    "hidden INTEGER DEFAULT 0 NOT NULL, favicon_id INTEGER DEFAULT 0 NOT NULL)")
REDUCED = "CREATE TABLE URLs(id INTEGER PRIMARY KEY, LAST_VISIT_TIME INTEGER, URL TEXT, title TEXT)"
TITLE = "Caf\u00e9 \u6771\u4eac \U0001f30d"
STAMP = 13370000000000000


class HistoryMatrix(unittest.TestCase):
    def database(self, ddl=CHROMIUM, ps=512, encoding="UTF-8"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "History #1"
        self.wal = Path(str(self.db) + "-wal")
        c = sqlite3.connect(self.db)
        self.addCleanup(c.close)
        c.execute(f"PRAGMA page_size={ps}")
        c.execute(f"PRAGMA encoding='{encoding}'")
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA wal_autocheckpoint=0")
        c.execute("PRAGMA secure_delete=OFF")
        c.execute(ddl)
        if ddl == FIREFOX:
            c.execute("PRAGMA user_version=87")
        elif ddl == CHROMIUM:
            c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            c.execute("INSERT INTO meta VALUES('version','70')")
        c.commit()
        return c

    def read(self):
        before = [p.read_bytes() for p in (self.db, self.wal)]
        result = carve_database(self.db, self.wal)
        self.assertEqual(before, [p.read_bytes() for p in (self.db, self.wal)])
        return result

    def test_history_matrix(self):
        for ddl in (CHROMIUM, LEGACY, FIREFOX, REDUCED):
            for ps, enc in ((512, "UTF-16le"), (4096, "UTF-8"), (65536, "UTF-16be")):
                with self.subTest(schema=ddl[:30], page=ps, encoding=enc):
                    c = self.database(ddl, ps, enc)
                    table, stamp, ts = ("moz_places", "last_visit_date", 1725526400000000) if ddl == FIREFOX else (
                        "urls", "last_visit_time", STAMP)
                    urls = [f"https://example.test/{i}/" + "a" * 1200 for i in range(10)]
                    c.executemany(f"INSERT INTO {table}(url,title,{stamp}) VALUES(?,?,?)",
                                  [(url, TITLE, ts+i) for i, url in enumerate(urls)])
                    c.commit()
                    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    c.execute(f"DELETE FROM {table} WHERE id BETWEEN 3 AND 6")
                    c.execute(f"UPDATE {table} SET {stamp}={stamp}+500 WHERE id=1")
                    c.commit()
                    r = self.read()
                    deleted = [row for row in r.records if row.status == "deleted"]
                    self.assertEqual({row.primary for row in deleted}, set(urls[2:6]))
                    self.assertEqual(len(deleted), 4)
                    self.assertTrue(all(row.secondary == TITLE for row in deleted))
                    self.assertEqual({x.status for x in r.records if x.primary == urls[0]},
                                     {"older_version", "wal_only"})
                    self.assertEqual(r.stats["deleted_in_wal"], 4)
                    if ps == 512:
                        self.assertGreaterEqual(r.stats["overflow_cells"], 4)
                    if ddl == CHROMIUM:
                        self.assertEqual(r.stats["chromium_version"], 70)
                    if ddl == FIREFOX:
                        self.assertEqual(r.stats["user_version"], 87)

    def test_wal_only_schema_and_delete_reinsert(self):
        c = self.database()
        url = "https://wal.example.test/" + "z" * 1800
        c.execute("INSERT INTO urls(url,last_visit_time) VALUES(?,?)", (url, STAMP))
        c.commit()
        c.execute("DELETE FROM urls")
        c.commit()
        self.assertEqual([(r.primary, r.status) for r in self.read().records], [(url, "deleted")])
        c.execute("INSERT INTO urls(url,last_visit_time) VALUES(?,?)", (url, STAMP))
        c.commit()
        self.assertEqual([(r.primary, r.status) for r in self.read().records], [(url, "wal_only")])

    def test_torn_commit_excludes_uncommitted_delete(self):
        c = self.database()
        c.executemany("INSERT INTO urls(url,last_visit_time) VALUES(?,?)",
                      [(f"https://example.test/{i}", STAMP) for i in range(200)])
        c.commit()
        c.execute("DELETE FROM urls")
        c.commit()
        log = self.db.parent / "torn"
        log.write_bytes(self.wal.read_bytes()[:-7])
        result = carve_database(self.db, log)
        self.assertTrue(any("Truncated" in w for w in result.warnings))
        self.assertTrue(any("uncommitted" in w for w in result.warnings))
        self.assertFalse(any(r.status == "deleted" for r in result.records))

    def test_damaged_live_tree_blocks_classification(self):
        c = self.database()
        c.execute("INSERT INTO urls(url,last_visit_time) VALUES('https://example.test/',?)", (STAMP,))
        c.commit()
        root = c.execute("SELECT rootpage FROM sqlite_master WHERE name='urls'").fetchone()[0]
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.close()
        with self.db.open("r+b") as fh:
            fh.seek((root-1)*512)
            fh.write(b"\xff")
        with self.assertRaises(CarveError):
            carve_database(self.db)

    def test_secure_delete_vacuum_and_new_trailing_column(self):
        c = self.database(LEGACY)
        c.execute("PRAGMA secure_delete=ON")
        c.executemany("INSERT INTO urls(url,last_visit_time) VALUES(?,?)",
                      [(f"https://example.test/{i}", STAMP) for i in range(220)])
        c.execute("ALTER TABLE urls ADD COLUMN future_field TEXT")
        c.execute("DELETE FROM urls WHERE id<200")
        c.commit()
        c.execute("VACUUM")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.assertFalse(self.read().records)

    def test_freelist_overflow_cycle_and_out_of_range_pointer(self):
        c = self.database()
        urls = {f"https://test.example/{i}/" + "z" * 1200 for i in range(80)}
        c.executemany("INSERT INTO urls(url,last_visit_time) VALUES(?,?)",
                      [(url, STAMP) for url in sorted(urls)])
        c.commit()
        c.execute("DELETE FROM urls")
        c.commit()
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.close()
        intact = carve_database(self.db)
        self.assertGreater(len(intact.records), 50)
        self.assertTrue({r.primary for r in intact.records} <= urls)
        original = self.db.read_bytes()
        row = intact.records[0]
        start = (row.page_no - 1) * 512
        page = original[start:start+512]
        count = int.from_bytes(page[3:5], "big")
        pointers = [int.from_bytes(page[i:i+2], "big") for i in range(8, 8 + count*2, 2)]
        end = min([p for p in pointers if p > row.offset] + [512])
        first = int.from_bytes(page[end-4:end], "big")
        self.assertTrue(2 <= first <= len(original)//512)
        for bad in (first, 0xffffffff, 0):
            with self.subTest(link=bad):
                damaged = bytearray(original)
                offset = (first - 1) * 512
                damaged[offset:offset+4] = bad.to_bytes(4, "big")
                self.db.write_bytes(damaged)
                result = carve_database(self.db)
                self.assertNotIn(row.primary, {r.primary for r in result.records})
                self.assertGreater(result.stats["overflow_skipped"], intact.stats["overflow_skipped"])

    def test_mismatched_page_size(self):
        self.database(ps=4096)
        log = self.wal
        self.database(ps=512)
        with self.assertRaises(CarveError):
            carve_database(self.db, log)
