import csv
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from finder.__main__ import load_shops, main, safe_cell
from finder.detect import find_phrases, find_software
from finder.fetch import Fetcher, Site, host_matches
from finder.score import score_shop

ROOT = Path(__file__).resolve().parent.parent
PROFILES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "profiles").glob("*.json")}
FIELD = PROFILES["field-service"]


def page(body: str) -> Site:
    return Site("https://shop.example", "ok", {"https://shop.example": body})


class Software(unittest.TestCase):
    def names(self, body):
        return [s.label for s in find_software(page(body), FIELD["software"])]

    def test_customer_portal_link_counts(self):
        self.assertEqual(self.names('<a href="https://clienthub.getjobber.com/x">Quote</a>'), ["Jobber"])

    def test_embedded_booking_widget_counts(self):
        self.assertEqual(self.names('<script form_url="https://clienthub.getjobber.com/f"></script>'), ["Jobber"])

    def test_link_to_vendor_homepage_does_not_count(self):
        self.assertEqual(self.names('<a href="https://www.getjobber.com/">a tool we reviewed</a>'), [])

    def test_name_in_text_does_not_count(self):
        self.assertEqual(self.names("<p>We looked at clienthub.getjobber.com once</p>"), [])

    def test_lookalike_domain_does_not_count(self):
        self.assertFalse(host_matches("notgetjobber.com", "getjobber.com"))
        self.assertFalse(host_matches("getjobber.com.evil.example", "getjobber.com"))

    def test_malformed_link_is_ignored(self):
        self.assertEqual(self.names('<a href="http://[broken">x</a>'), [])


class Phrases(unittest.TestCase):
    def keys(self, body):
        return [s.key for s in find_phrases(page(body), FIELD["phrases"])]

    def test_hiring_with_evidence(self):
        found = find_phrases(page("<p>We are hiring a crew lead</p>"), FIELD["phrases"])
        self.assertEqual(found[0].key, "hiring")
        self.assertIn("crew lead", found[0].evidence)

    def test_script_text_is_not_visible_text(self):
        self.assertEqual(self.keys("<script>var a='we are hiring'</script>"), [])


class Scoring(unittest.TestCase):
    shop = {"company": "Blue Heron Lawn Care", "reviews": 84}

    def test_reasons_add_up_to_the_score(self):
        signals = find_software(page('<a href="https://clienthub.getjobber.com/x">Q</a>'), FIELD["software"])
        score, reasons = score_shop(self.shop, signals, FIELD)
        self.assertEqual(score, 80)
        self.assertEqual(sum(int(r.rsplit('(', 1)[1].rstrip(')')) for r in reasons), score)

    def test_unknown_review_count_earns_nothing(self):
        score, _ = score_shop({"company": "X", "reviews": None}, [], FIELD)
        self.assertEqual(score, 0)

    def test_every_profile_scores_only_signals_it_can_detect(self):
        for name, profile in PROFILES.items():
            detectable = {rule["key"] for rule in profile["phrases"]}
            self.assertLessEqual(set(profile["scoring"]["signals"]), detectable, name)
            self.assertLessEqual(set(profile["scoring"]["software"]), {s["name"] for s in profile["software"]}, name)


class Files(unittest.TestCase):
    def test_reads_messy_headers_and_drops_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "in.csv"
            path.write_text("Company,Tier,Website,Reviews\nA,x,a.example,\"1,204\"\nA,x,a.example/,3\nB,x,,\n", encoding="utf-8-sig")
            shops = load_shops(path)
        self.assertEqual([(s["company"], s["reviews"]) for s in shops], [("A", 1204), ("B", None)])

    def test_web_text_cannot_become_a_spreadsheet_formula(self):
        self.assertEqual(safe_cell("=HYPERLINK(1)"), "'=HYPERLINK(1)")

    def test_same_engine_ranks_software_companies(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "ranked.csv"
            main([str(ROOT / "samples/b2b.csv"), "--offline", str(ROOT / "samples/sites"),
                  "--profile", str(ROOT / "profiles/b2b-saas.json"), "--out", str(out)])
            with out.open(encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual([r["company"] for r in rows][:2], ["Northlight Payroll", "Ferro Logistics Cloud"])
        self.assertEqual(rows[-1]["score"], "0")

    def test_demo_runs_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "ranked.csv"
            main([str(ROOT / "samples/shops.csv"), "--offline", str(ROOT / "samples/sites"),
                  "--profile", str(ROOT / "profiles/field-service.json"), "--out", str(out)])
            with out.open(encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]["company"], "Blue Heron Lawn Care")
        self.assertEqual((rows[-1]["status"], rows[-1]["score"]), ("no_website", ""))


class _Shop(BaseHTTPRequestHandler):
    pages = {
        "/robots.txt": "User-agent: *\nDisallow: /private-careers\n",
        "/": '<a href="/careers">Careers</a><a href="/private-careers">x</a><a href="/gallery">Photos</a>',
        "/careers": "<p>We are hiring</p>",
        "/private-careers": "<p>secret</p>",
    }

    def do_GET(self):
        body = self.pages.get(self.path)
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write((body or "").encode())

    def log_message(self, *args):
        pass


class Fetching(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), _Shop)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_follows_useful_pages_and_obeys_robots(self):
        site = Fetcher(delay=0).fetch(self.base + "/")
        self.assertEqual(sorted(u.replace(self.base, "") for u in site.pages), ["/", "/careers"])

    def test_problem_sites_return_a_reason(self):
        fetcher = Fetcher(delay=0, timeout=1)
        self.assertEqual(fetcher.fetch("").status, "no_website")
        self.assertEqual(fetcher.fetch("https://www.instagram.com/shop").status, "social_only")
        self.assertTrue(fetcher.fetch("http://127.0.0.1:1/").status.startswith("error"))


if __name__ == "__main__":
    unittest.main()
