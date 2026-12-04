import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.analysis.ecml_pkdd_eval import build_rows, knn_predict

FIXTURE = """<?xml version="1.0"?>
<dataset xmlns="http://www.example.org/ECMLPKDD">
  <sample id="1">
    <reqContext><os>UNIX</os></reqContext>
    <class><type>Valid</type><inContext>TRUE</inContext></class>
    <request><method>GET</method><protocol>HTTP/1.1</protocol>
      <uri><![CDATA[/a/b.php]]></uri><query><![CDATA[x=1&y=%27]]></query>
      <headers><![CDATA[Host: example.org
user-agent: UA/1.0
Accept: text/html
Accept: */*
Via: 1.1 proxy
]]></headers>
    </request>
  </sample>
  <sample id="2">
    <class><type>SqlInjection</type><inContext>FALSE</inContext><attackIntervall>body:0-9</attackIntervall></class>
    <request><method>POST</method><protocol>HTTP/1.0</protocol>
      <uri><![CDATA[/login]]></uri><headers><![CDATA[Host: h
]]></headers><body><![CDATA[u=' or 1=1]]></body>
    </request>
  </sample>
  <sample id="3">
    <class><type>XSS</type><inContext>TRUE</inContext></class>
    <request><method>GET</method><protocol>HTTP/1.0</protocol><uri><![CDATA[/]]></uri><headers><![CDATA[]]></headers></request>
  </sample>
  <sample id="4">
    <class><type>SSI</type><type>OsCommanding</type><inContext>TRUE</inContext></class>
    <request><method>GET</method><protocol>HTTP/1.0</protocol><uri><![CDATA[/]]></uri><headers><![CDATA[]]></headers></request>
  </sample>
</dataset>
"""


class EcmlPkddTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "fixture.xml"
        self.path.write_text(FIXTURE, encoding="utf-8")

    def tearDown(self):
        self.dir.cleanup()

    def test_filters_to_single_label_shared_classes(self):
        rows, stats = build_rows(self.path)
        self.assertEqual([r["label"] for r in rows], ["NORMAL", "SQL_INJECTION"])
        self.assertEqual(stats["excluded_single"], {"XSS": 1})
        self.assertEqual(stats["multi_label"], {"SSI+OsCommanding": 1})
        self.assertEqual(rows[1]["in_context"], "FALSE")

    def test_request_text_matches_srbh_canonical_format(self):
        rows, _ = build_rows(self.path)
        text = rows[0]["request_text"]
        request = json.loads(text)
        self.assertEqual(text, json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        self.assertEqual(set(request), {"method", "uri", "protocol", "headers", "body"})
        self.assertEqual(request["uri"], "/a/b.php?x=1&y=%27")
        self.assertEqual(len(request["headers"]), 11)
        self.assertEqual(request["headers"]["User-Agent"], "UA/1.0")  # tên header không phân biệt hoa thường
        self.assertEqual(request["headers"]["Accept"], "text/html, */*")  # header lặp được nối lại
        self.assertEqual(request["headers"]["Cookie"], "")
        self.assertNotIn("Via", request["headers"])
        self.assertEqual(json.loads(rows[1]["request_text"])["body"], "u=' or 1=1")

    def test_knn_restricted_to_allowed_labels(self):
        pool = np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]], dtype=np.float32)
        labels = ["CODE_INJECTION", "CODE_INJECTION", "NORMAL"]
        x = np.array([[1.0, 0.0]], dtype=np.float32)
        self.assertEqual(knn_predict(x, pool, labels, k=2), ["CODE_INJECTION"])
        self.assertEqual(knn_predict(x, pool, labels, allowed=["NORMAL"], k=1), ["NORMAL"])


if __name__ == "__main__":
    unittest.main()
