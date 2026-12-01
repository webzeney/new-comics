import unittest
from types import SimpleNamespace

from newcomics import build


def book(title, url):
    return SimpleNamespace(title=title, amazon_image=url)


class AmazonPlaceholderTest(unittest.TestCase):
    def test_placeholders(self):
        books = [
            book("作品A 1", "https://m.media-amazon.com/images/I/41AAAA._SL500_.jpg"),
            book("別の作品B 2", "https://m.media-amazon.com/images/I/41AAAA._SL500_.jpg"),
            book("ツノカクシ 全１巻", "https://m.media-amazon.com/images/I/51BBBB._SL500_.jpg"),
            book("ツノカクシ（全1）", "https://m.media-amazon.com/images/I/51BBBB._SL500_.jpg"),
            book("作品C 3", "https://m.media-amazon.com/images/I/61CCCC._SL500_.jpg"),
            book("作品D 4", None),
        ]
        dummy = build.amazon_placeholders(books)
        self.assertIn("41AAAA", dummy)
        self.assertIn(build.AMAZON_NO_IMAGE, dummy)
        self.assertNotIn("51BBBB", dummy)
        self.assertNotIn("61CCCC", dummy)
        self.assertEqual(build.amazon_image_id("https://m.media-amazon.com/images/I/01MKUOLsA5L._SL500_.gif"), "01MKUOLsA5L")


    def test_rakuten_provisional(self):
        self.assertTrue(build.rakuten_provisional("https://thumbnail.image.rakuten.co.jp/@0_mall/book/cabinet/2348/9784088852348.gif"))
        self.assertTrue(build.rakuten_provisional("https://thumbnail.image.rakuten.co.jp/@0_mall/book/cabinet/2348/9784088852348.gif?_ex=200x200"))
        self.assertFalse(build.rakuten_provisional("https://thumbnail.image.rakuten.co.jp/@0_mall/book/cabinet/0617/9784041180617_1_7.jpg"))
        self.assertFalse(build.rakuten_provisional(None))


if __name__ == "__main__":
    unittest.main()
