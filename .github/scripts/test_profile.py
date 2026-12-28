"""Offline checks for the public profile before publishing to Pages."""

import json
import re
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[2]
HOME = "https://sujitsilas.github.io/"


class Page(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags = []
        self.feed(document)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def select(self, tag, **attrs):
        return [a for name, a in self.tags if name == tag
                and all(a.get(k) == v for k, v in attrs.items())]


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.page = Page(cls.html)
        cls.text = (ROOT / "llms.txt").read_text(encoding="utf-8")
        data = re.search(r'<script type="application/ld\+json">(.*?)</script>', cls.html, re.S)
        cls.graph = json.loads(data[1])["@graph"]

    def test_google_tag(self):
        loaders = [s["src"] for s in self.page.select("script")
                   if s.get("src", "").startswith("https://www.googletagmanager.com/gtag/js?id=")]
        ids = re.findall(r"""gtag\(['"]config['"],\s*['"](G-[A-Z0-9]+)['"]""", self.html)
        self.assertEqual(len(loaders), 1)
        self.assertEqual(len(ids), 1)
        self.assertTrue(loaders[0].endswith("id=" + ids[0]))

    def test_crawlable_urls(self):
        canonical, = self.page.select("link", rel="canonical")
        self.assertEqual(canonical["href"], HOME)
        for agent in ("robots", "googlebot"):
            for meta in self.page.select("meta", name=agent):
                self.assertFalse({"none", "noindex", "nofollow"} &
                                 set(re.split(r"[\s,]+", meta["content"].lower())))
        rules = RobotFileParser()
        rules.parse((ROOT / "robots.txt").read_text(encoding="utf-8").splitlines())
        self.assertIn(HOME + "sitemap.xml", rules.site_maps())
        locations = {e.text for e in ET.parse(ROOT / "sitemap.xml").iterfind(".//{*}loc")}
        self.assertIn(HOME, locations)
        cv, = self.page.select("a", type="application/pdf")
        self.assertIn(urljoin(HOME, cv["href"]), locations)
        for url in locations | {HOME + "llms.txt"}:
            self.assertTrue(url.startswith(HOME))
            self.assertTrue((ROOT / (url[len(HOME):] or "index.html")).is_file())
            self.assertTrue(rules.can_fetch("Googlebot", url))
            self.assertTrue(rules.can_fetch("*", url))

    def test_person_and_papers(self):
        profile, = [item for item in self.graph if item["@type"] == "ProfilePage"]
        person, = [item for item in self.graph if item["@type"] == "Person"]
        self.assertEqual(profile["url"], HOME)
        self.assertEqual(profile["mainEntity"]["@id"], person["@id"])
        self.assertIn(person["name"], self.text)
        self.assertIn(person["identifier"], person["sameAs"])
        self.assertEqual(set(person["sameAs"]), {a["href"] for a in self.page.select("a", rel="me")})
        self.assertIn(profile["relatedLink"], self.text)
        self.assertTrue(self.page.select("link", rel="alternate", href="llms.txt"))
        papers = [i for i in self.graph if i["@type"] == "ScholarlyArticle"]
        self.assertEqual(len(papers), len(self.page.select("article")))
        self.assertEqual([i["@id"] for i in papers], [i["@id"] for i in profile["mentions"]])
        for paper in papers:
            self.assertEqual(sum(a.get("@id") == person["@id"] for a in paper["author"]), 1)
            self.assertIn(paper["url"], self.text)
            self.assertIn(paper["headline"], self.text)
