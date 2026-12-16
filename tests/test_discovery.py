import unittest

from pydantic import ValidationError

from discovery import extract_links
from main import Registration


class DiscoveryTests(unittest.TestCase):
    def test_multiple_containers_nested_anchors_and_document_base(self):
        html = b"""
            <base href="../articles/"><a href="/outside">Outside</a>
            <section class="feed"><p><a href="one?q=1#title">One</a></p>
            <aside class="feed"><a href="one?q=1">Duplicate</a></aside></section>
            <section class="feed"><a href="//other.test/two">Two</a></section>
        """
        self.assertEqual(extract_links(html, "https://site.test/news/today", ".feed"), [
            "https://other.test/two", "https://site.test/articles/one?q=1",
        ])

    def test_invalid_links_do_not_hide_valid_siblings(self):
        html = b"""<main><a href="#top"></a><a href=""></a><a></a>
            <a href="javascript:void(0)"></a><a href="mailto:hi@site.test"></a>
            <a href="https://[broken"></a><a href="/ok"></a></main>"""
        self.assertEqual(extract_links(html, "https://site.test/", "main"), ["https://site.test/ok"])
        self.assertEqual(extract_links(html, "https://site.test/", ".missing"), [])

    def test_selector_validation_at_registration(self):
        for invalid in (" ", "main[", ":unsupported-pseudo"):
            with self.subTest(selector=invalid), self.assertRaises(ValidationError):
                Registration(url="https://site.test", selector=invalid)
