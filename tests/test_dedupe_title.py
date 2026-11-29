import unittest

from newcomics import db, store


class TitleDedupeTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        pid = db.ensure_publisher(self.conn, "pub", "出版社", None, "test")
        self.pid = pid
        def add(key, title, isbn, date, vol=None):
            self.conn.execute(
                "INSERT INTO books (source_key, isbn13, title, title_raw, volume, publisher_id, release_date, first_seen_at, last_seen_at, updated_at, authors) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'x', 'x', 'x', '[]')", (key, isbn, title, title, vol, pid, date))
        add("a", "作品 4 特装版 小冊子付き", "9784301008675", "2026-11-06", 4)
        add("b", "作品 4 特装版 小冊子付き", None, "2026-11-06")
        add("c", "作品 4", "9784301008668", "2026-11-06", 4)
        add("d", "別の本 1", None, "2026-11-06")
        add("e", "作品 4 特装版 小冊子付き", None, "2026-12-01")

    def test_merges_only_same_title_and_date(self):
        self.assertEqual(store.merge_isbnless_by_title(self.conn, self.pid), 1)
        keys = {r["source_key"] for r in self.conn.execute("SELECT source_key FROM books")}
        self.assertEqual(keys, {"a", "c", "d", "e"})


class LooseTitleTest(unittest.TestCase):
    def test_variants(self):
        k = store.loose_title_key
        self.assertEqual(k("作品 上巻"), k("作品 上"))
        self.assertEqual(k("作品 下巻"), k("作品（下）"))
        self.assertEqual(k("作品 全１巻"), k("作品（全1）"))
        self.assertEqual(k("作品 第２巻"), k("作品（2）"))
        self.assertEqual(k("作品 2巻"), k("作品 2"))
        self.assertNotEqual(k("作品 2"), k("作品 12"))
        self.assertNotEqual(k("作品 上"), k("作品 下"))
        self.assertNotEqual(k("作品 4 特装版"), k("作品 4"))

    def test_merge_rakuten_copy(self):
        conn = db.connect(":memory:")
        pid = db.ensure_publisher(conn, "pub", "出版社", None, "test")
        def add(key, title, isbn, date, image=None, url=None):
            conn.execute(
                "INSERT INTO books (source_key, isbn13, title, title_raw, publisher_id, release_date, first_seen_at, last_seen_at, updated_at, authors, image_url, rakuten_url, origin) "
                "VALUES (?, ?, ?, ?, ?, ?, 'x', 'x', 'x', '[]', ?, ?, ?)", (key, isbn, title, title, pid, date, image, url, "rakuten" if key.startswith("rakuten:") else "publisher"))
        add("p1", "作品 上巻", None, "2026-12-14")
        add("rakuten:1", "作品 上", "9784785983499", "2026-12-14", "https://thumbnail.image.rakuten.co.jp/a.jpg", "https://books.rakuten.co.jp/rb/1/")
        add("p2", "作品 4 特装版", None, "2026-12-14")
        add("rakuten:2", "作品 4", "9784785983505", "2026-12-14", "https://thumbnail.image.rakuten.co.jp/b.jpg", "https://books.rakuten.co.jp/rb/2/")
        self.assertEqual(store.merge_rakuten_copies(conn), 1)
        rows = {r["source_key"]: r for r in conn.execute("SELECT * FROM books")}
        self.assertEqual(set(rows), {"p1", "p2", "rakuten:2"})
        self.assertEqual(rows["p1"]["image_url"], "https://thumbnail.image.rakuten.co.jp/a.jpg")
        self.assertIsNone(rows["p1"]["isbn13"])


if __name__ == "__main__":
    unittest.main()
