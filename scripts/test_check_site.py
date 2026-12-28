"""The published page passes, and each planted fault is refused for its own cause."""

import shutil
import tempfile
import unittest
from pathlib import Path

import check_site

PUBLIC = Path(__file__).resolve().parents[1] / "public"
END = "</main>"
POLICY = check_site.POLICY
FAULTS = [
    (END, "<script>x</script></main>", "tag <script>"),
    (END, "<svg/onload=x()></main>", "tag <svg>"),
    (END, '<img srcset="https://example.org/a"></main>', "tag <img>"),
    ("<main>", '<main>\n<p\nonclick="x">', "attribute onclick"),
    (END, '<a href="#a" href="#b">x</a></main>', "attribute href"),
    (END, "<a href='https://example.org/'>x</a></main>", "outside the project"),
    (END, "<a href=https://example.org/>x</a></main>", "outside the project"),
    (END, '<a href = "https://example.org/">x</a></main>', "outside the project"),
    (END, '<a href="https://github.com.example.org/FantasmaGlad/">x</a></main>', "outside the project"),
    (END, '<a href="https://github.com@example.org/FantasmaGlad/">x</a></main>', "outside the project"),
    (END, '<a href="https://github.com/other/x">x</a></main>', "outside the project"),
    (END, '<a href="http://github.com/FantasmaGlad/x">x</a></main>', "outside the project"),
    (END, '<a href="//example.org/">x</a></main>', "outside the project"),
    (END, '<a href="javascript:x()">x</a></main>', "outside the project"),
    (END, '<a href="https://github.com/FantasmaGlad/../other/x">x</a></main>', "unsafe address"),
    (END, '<a href="https://github.com/FantasmaGlad/%2e%2e/other/x">x</a></main>', "unsafe address"),
    (END, '<a href="../other">x</a></main>', "unsafe address"),
    (END, '<a href="/ariane">x</a></main>', "absent file"),
    (END, '<a href="#nowhere">x</a></main>', "absent anchor"),
    ('href="style.css"', 'href="other.css"', "absent file"),
    ('rel="stylesheet"', 'rel="preload"', "other than a style sheet"),
    ("</head>", '<meta http-equiv="refresh" content="0;url=https://example.org"></head>', "security policy"),
    (POLICY, POLICY + "; script-src *", "security policy"),
    ('<meta http-equiv="Content-Security-Policy"', '<meta name="x"', "security policy"),
    ("<main>", f"<main><!-- {POLICY} -->", "comment"),
    ('<html lang="en">', "<html>", "language"),
    ("<title>", "<title>a</title><title>", "one <title>"),
    ('<meta charset="utf-8">', '<p>x</p><meta charset="utf-8">', "does not start with"),
    ('<meta charset="utf-8">', 'x<meta charset="utf-8">', "does not start with"),
    ("<head>", "<head></head><body>", "does not start with"),
    ('<meta charset="utf-8">', '<meta name="description" content="x"><meta charset="utf-8">', "does not start with"),
    ('<meta charset="utf-8">', '\u00a0<meta charset="utf-8">', "does not start with"),
    ('<meta charset="utf-8">', '&nbsp;<meta charset="utf-8">', "does not start with"),
    ('<meta charset="utf-8">', '&#1;<meta charset="utf-8">', "does not start with"),
    ('<meta charset="utf-8">', '<meta charset="utf-8">\u2003', "does not start with"),
    ('<meta charset="utf-8">', '<meta charset="utf-16">', "does not start with"),
    ('href="style.css"', 'href="https://github.com/FantasmaGlad/x/style.css"', "beside the page"),
    ('content="no-referrer"', 'content="unsafe-url"', "meta referrer"),
    ('name="referrer"', 'name="robots"', "meta robots"),
    (END, '<a href="index.html#nowhere">x</a></main>', "nothing after its name"),
    (END, '<a\x00 href="https://example.org/">x</a></main>', "control character"),
]


class Site(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name) / "site"
        shutil.copytree(PUBLIC, self.site)
        self.index = self.site / "index.html"

    def refused(self, cause):
        found = check_site.problems(self.site)
        self.assertTrue(any(cause in problem for problem in found), (cause, found))

    def test_the_published_page_passes(self):
        self.assertEqual(check_site.problems(self.site), [])
        self.assertEqual(check_site.main([str(PUBLIC)]), 0)

    def test_each_fault_in_the_page_is_refused(self):
        text = self.index.read_text(encoding="utf-8")
        for before, after, cause in FAULTS:
            with self.subTest(after=after):
                self.assertIn(before, text)
                self.index.write_text(text.replace(before, after, 1), encoding="utf-8")
                self.refused(cause)

    def test_a_page_in_a_folder_reads_its_own_folder(self):
        (self.site / "more").mkdir()
        shutil.copy(self.index, self.site / "more/index.html")
        self.refused("absent file style.css")
        shutil.copy(self.site / "style.css", self.site / "more/style.css")
        self.assertEqual(check_site.problems(self.site), [])

    def test_an_anchor_of_the_page_passes(self):
        text = self.index.read_text(encoding="utf-8")
        self.index.write_text(text.replace(END, '<h2 id="end">x</h2><a href="#end">x</a></main>'), encoding="utf-8")
        self.assertEqual(check_site.problems(self.site), [])

    def test_a_style_sheet_that_loads_or_hides_something_is_refused(self):
        for rule in ("a{background:url(x)}", '@import "x";', 'a{background:image-set("x" 1x)}', "a{background:u\\72l(x)}"):
            with self.subTest(rule=rule):
                (self.site / "style.css").write_text(rule, encoding="utf-8")
                self.refused("style sheet loads or hides")

    def test_another_kind_of_file_is_refused(self):
        (self.site / "logo.svg").write_text("<svg/>", encoding="utf-8")
        self.refused("logo.svg: this kind of file")
        (self.site / "logo.svg").unlink()
        (self.site / "link.html").symlink_to(self.index)
        self.refused("link.html: this kind of file")

    def test_an_empty_site_is_refused(self):
        self.index.unlink()
        self.refused("index.html is absent")
        self.assertEqual(check_site.main([str(self.site)]), 1)
        self.assertEqual(check_site.main([]), 2)


if __name__ == "__main__":
    unittest.main()
