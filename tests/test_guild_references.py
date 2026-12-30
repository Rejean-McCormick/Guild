import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("collector", Path(__file__).resolve().parents[1] / "scripts" / "download_guild_references.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

PDF = b"%PDF-1.7\nsynthetic fixture\n%%EOF\n"
XML = b"""<article><front><article-meta><article-id pub-id-type="pmc">123</article-id>
<permissions><license><license-p>CC BY 4.0</license-p></license></permissions>
</article-meta></front><body><p>Synthetic fixture only</p></body></article>"""


class FakeClient:
    def __init__(self, *args): pass
    def get(self, url, max_bytes, accept):
        if "/search?" in url:
            result = {"hitCount": 2, "resultList": {"result": [
                {"source": "MED", "id": "1", "title": "Synthetic article", "doi": "10.1234/example", "pmcid": "PMC123", "isOpenAccess": "Y"},
                {"source": "PMC", "id": "PMC123", "title": "Synthetic article duplicate", "doi": "10.1234/example", "pmcid": "PMC123", "isOpenAccess": "Y"}
            ]}}
            return json.dumps(result).encode(), url, "application/json", {}
        if url.endswith("/fullTextXML"):
            return XML, url, "application/xml", {}
        if "fail.pdf" in url:
            return b"<html>Access denied</html>", url, "text/html", {}
        return PDF, url, "application/pdf", {}


class TestCollector(unittest.TestCase):
    def test_pdf_validation(self):
        m.validate_pdf(PDF)
        for invalid in (b"<html>", b"%PDF-1.7\nno end"):
            with self.assertRaises(ValueError):
                m.validate_pdf(invalid)

    def test_xml_license_and_identity(self):
        self.assertEqual(m.xml_info(XML, "PMC123")[0]["text"], "CC BY 4.0")
        with self.assertRaises(ValueError):
            m.xml_info(XML, "PMC999")
        with self.assertRaises(ValueError):
            m.xml_info(b"<html>Not an article</html>", "PMC123")

    def test_content_addressed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            a, b = m.store_blob(p, PDF, "pdf"), m.store_blob(p, PDF, "pdf")
            self.assertEqual(a["status"], "downloaded")
            self.assertEqual(b["status"], "unchanged")
            self.assertEqual(a["path"], b["path"])
            self.assertEqual(len(list(p.rglob("document.pdf"))), 1)

    def test_security(self):
        for url in ("http://example.org/a", "https://example.org@evil.org/file", "https://evil.org"):
            with self.assertRaises(ValueError):
                m.safe_https(url, {"example.org"})

    def test_merge_identifiers(self):
        records, index = {}, {}
        m.merge_record(records, index, {"id":"a", "doi":"10.1/A", "topics":["one"]})
        m.merge_record(records, index, {"id":"b", "pmcid":"PMC123", "topics":["two"]})
        m.merge_record(records, index, {"id":"c", "doi":"10.1/a", "pmcid":"PMC123", "topics":["three"]})
        self.assertEqual(len(records), 1)
        self.assertEqual(set(records["a"]["topics"]), {"one", "two", "three"})

    def test_full_pipeline_success_partial_failure_and_relaunch(self):
        with tempfile.TemporaryDirectory() as d, patch.object(m, "Client", FakeClient):
            dest = Path(d) / "corpus"
            catalog = Path(d) / "test.json"
            sources = [{"id":"ok", "title":"Synthetic PDF", "topics":["test"], "url":"https://example.org/good.pdf", "download":"https://example.org/good.pdf"},
                       {"id":"bad", "title":"Synthetic error", "topics":["test"], "url":"https://example.org/fail.pdf", "download":"https://example.org/fail.pdf"},
                       {"id":"book", "title":"Commercial notice", "topics":["test"], "url":"https://example.org/book"}]
            catalog.write_text(json.dumps({"schema_version":1,"sources":sources,"discovery":[{"topic":"test","query":"test"}]}))
            argv = ["--catalog",str(catalog),"--dest",str(dest)]
            self.assertEqual(m.main(argv),1)
            first_run = json.loads((dest/"latest.json").read_text())["run"]
            first = json.loads((dest/first_run/"catalog.json").read_text())
            self.assertEqual(first["counts"], {"downloaded":2, "error":1, "metadata-only":1})
            self.assertEqual(len(first["records"]), 4)
            self.assertEqual(m.main(argv),1)
            second_run = json.loads((dest/"latest.json").read_text())["run"]
            second = json.loads((dest/second_run/"catalog.json").read_text())
            self.assertEqual(second["counts"]["unchanged"],2)
            self.assertNotEqual(first_run, second_run)
            self.assertTrue((dest/first_run/"catalog.json").exists())
            self.assertEqual(len(list((dest/"objects").rglob("document.*"))),2)
            self.assertTrue((dest/second_run/"catalog.csv").exists())

    def test_offline_no_network(self):
        with tempfile.TemporaryDirectory() as d, patch.object(m.Client, "get", side_effect=AssertionError("network")):
            self.assertEqual(m.main(["--dest",d,"--offline"]),0)
            latest = json.loads((Path(d)/"latest.json").read_text())
            self.assertEqual(latest["counts"]["metadata-only"],23)

    def test_interrupt_never_publishes_success_receipt(self):
        with tempfile.TemporaryDirectory() as d, patch.object(m.Client, "get", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                m.main(["--dest",d,"cmq-evaluation-acte"])
            self.assertFalse((Path(d)/"latest.json").exists())


if __name__ == "__main__":
    unittest.main()
