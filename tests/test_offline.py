import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402
import render_gateway  # noqa: E402

JWKS = {"keys": [{"kty": "RSA", "kid": "k1", "n": "abc", "e": "AQAB"}]}
DEMO = {"input_tokens": 5, "output_tokens": 7, "gateway_request_id": "req-1"}
GENERATION = {"type": "GENERATION", "usageDetails": {"input": 5, "output": 7},
              "metadata": {"gateway_request_id": "req-1"}}
PROBE = {**dict.fromkeys(check.REFUSED, 401),
         "reach_gateway": "open", "reach_foundry": "blocked", "reach_langfuse": "blocked"}


class Gateway(unittest.TestCase):
    def test_every_api_requires_a_token_signed_by_the_cluster(self):
        for api in render_gateway.render("https://issuer", JWKS)["apis"].values():
            self.assertNotIn("@@", api["policies_xml"])
            first = ET.fromstring(api["policies_xml"]).findall("inbound/*")[1]
            self.assertEqual(first.tag, "validate-jwt")
            self.assertEqual(first.find("issuer-signing-keys/key").get("id"), "k1")
            self.assertEqual(first.findtext("issuers/issuer"), "https://issuer")
            self.assertTrue(first.findtext("required-claims/claim/value"))

    def test_no_signing_key_is_an_error(self):
        with self.assertRaises(SystemExit):
            render_gateway.render("https://issuer", {"keys": []})

    def test_foundry_trusts_the_issuer_the_gateway_uses(self):
        gateway = json.loads((ROOT / "config/apim.json").read_text())
        foundry = json.loads((ROOT / "config/foundry.json").read_text())
        trusted = foundry["auth"]["entra"]["trusted_issuers"][0]["issuer"]
        self.assertEqual(gateway["workload_identity"]["issuer"], trusted)
        self.assertTrue(foundry["auth"]["disable_local_auth"])


class Checks(unittest.TestCase):
    def outcome(self, checks):
        return all(passed for _, passed in checks)

    def test_good_evidence_passes(self):
        self.assertTrue(self.outcome(check.probe_checks(PROBE)))
        self.assertTrue(self.outcome(check.trace_checks(DEMO, [GENERATION])))

    def test_each_bad_probe_result_fails(self):
        for name in PROBE:
            for bad in (200, 500, "gaierror"):
                with self.subTest(name=name, bad=bad):
                    self.assertFalse(self.outcome(check.probe_checks({**PROBE, name: bad})))

    def test_bad_traces_fail(self):
        for bad in ([], [GENERATION, GENERATION], [{**GENERATION, "usageDetails": {"input": 5, "output": 8}}],
                    [{**GENERATION, "metadata": {}}]):
            self.assertFalse(self.outcome(check.trace_checks(DEMO, bad)))


class Pins(unittest.TestCase):
    def test_everything_is_pinned(self):
        versions = (ROOT / "versions.env").read_text()
        for name in ("APIM_SIMULATOR_REF", "AIFOUNDRY_SIMULATOR_REF"):
            self.assertRegex(versions, rf"(?m)^{name}=[0-9a-f]{{40}}$")
        self.assertRegex(versions, r"(?m)^LANGFUSE_CHART_SHA256=[0-9a-f]{64}$")
        for path in (ROOT / "deploy").glob("*.yaml"):
            for image in re.findall(r"image: (\S+)", path.read_text()):
                self.assertTrue(image.startswith("lab/") or "@sha256:" in image, image)


if __name__ == "__main__":
    unittest.main()
