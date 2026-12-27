import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "app")]
import check  # noqa: E402
import probe  # noqa: E402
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


class Verdict(unittest.TestCase):
    """Run check.py's main() on evidence files, with the two live reads replaced."""

    def verdict(self, observations=(GENERATION,), probe_result=PROBE, foundry=401, secrets="\n"):
        with tempfile.TemporaryDirectory() as path:
            Path(path, "demo.json").write_text(json.dumps({**DEMO, "trace_id": "t1"}))
            Path(path, "probe.json").write_text(json.dumps(probe_result))
            Path(path, "secrets.txt").write_text(secrets)
            with (mock.patch.multiple(check, fetch_observations=lambda _: list(observations),
                                      foundry_status=lambda: foundry),
                  mock.patch.object(sys, "argv", ["check.py", path]), mock.patch("builtins.print") as printed):
                code = check.main()
        return code, [call.args[1] for call in printed.call_args_list if call.args[0] == "FAIL"]

    def test_good_evidence_exits_0(self):
        for foundry in (401, 403):
            self.assertEqual(self.verdict(foundry=foundry), (0, []))

    def test_each_failed_check_is_named_and_exits_1(self):
        for name, evidence in {
            "Langfuse holds one generation": {"observations": (GENERATION, GENERATION)},
            "demo cannot reach Foundry": {"probe_result": {**PROBE, "reach_foundry": "open"}},
            "Foundry refuses API keys": {"foundry": 200},
            "demo and collector namespaces hold no Secret": {"secrets": "secret/leaked\n"},
        }.items():
            with self.subTest(name=name):
                self.assertEqual(self.verdict(**evidence), (1, [name]))


class Probe(unittest.TestCase):
    def test_what_the_probe_prints_is_what_the_checks_read(self):
        def reach(host, port):
            return "open" if host.startswith("apim.gateway.") else "blocked"

        with (mock.patch.multiple(probe, post=lambda *_: 401, reach=reach), mock.patch("time.sleep"),
              mock.patch.object(Path, "read_text", return_value="token"),
              mock.patch("builtins.print") as printed):
            probe.main()
        checks = list(check.probe_checks(json.loads(printed.call_args[0][0])))
        self.assertEqual(len(checks), len(PROBE))
        self.assertTrue(all(passed for _, passed in checks), checks)

    def test_a_name_that_does_not_resolve_is_reported_not_raised(self):
        with mock.patch("socket.getaddrinfo", side_effect=probe.socket.gaierror(8, "unknown")):
            self.assertEqual(probe.reach("nowhere.invalid", 8000), "gaierror")


class Wiring(unittest.TestCase):
    """Names that must agree across files, and that only `make e2e` would otherwise catch."""

    manifests = [doc for path in sorted((ROOT / "deploy").glob("*.yaml")) for doc in path.read_text().split("\n---\n")]
    sources = [path.read_text() for folder in ("app", "config", "deploy", "scripts")
               for path in sorted((ROOT / folder).rglob("*")) if path.suffix in (".py", ".json", ".yaml", ".xml")]

    def test_every_in_cluster_address_names_a_service_and_port_deployed_here(self):
        services = {"langfuse-web.langfuse:3000"}  # the chart's, not ours
        for doc in self.manifests:
            if re.search(r"(?m)^kind: Service$", doc):
                name, namespace = re.search(r"(?m)^  name: (\S+)\n  namespace: (\S+)$", doc).groups()
                services |= {f"{name}.{namespace}:{port}" for port in re.findall(r"- port: (\d+)", doc)}
        used = {match for text in self.sources
                for match in re.findall(r"\b([\w-]+\.[\w-]+)\.svc\.cluster\.local\W+(\d+)", text)}
        self.assertGreaterEqual(len(used), 4)
        for host, port in used:
            self.assertIn(f"{host}:{port}", services)

    def test_every_token_matches_the_one_policy_that_accepts_it(self):
        """Each policy names an audience and a caller; some pod must mount exactly that token."""
        mounted = set()
        for doc in self.manifests:
            account = re.search(r"serviceAccountName: (\S+)", doc)
            for audience in re.findall(r'serviceAccountToken: .*audience: "([^"]+)"', doc):
                namespace = re.search(r"(?m)^  namespace: (\S+)$", doc)[1]
                mounted.add((audience, f"system:serviceaccount:{namespace}:{account[1]}"))
        for path in sorted((ROOT / "config/policies").glob("*.xml")):
            jwt = ET.fromstring(path.read_text()).find("inbound/validate-jwt")
            accepted = (jwt.findtext("audiences/audience"), jwt.findtext("required-claims/claim/value"))
            self.assertIn(accepted, mounted, path.name)


class Pins(unittest.TestCase):
    def test_everything_is_pinned(self):
        versions = (ROOT / "versions.env").read_text()
        for name in ("APIM_SIMULATOR_REF", "AIFOUNDRY_SIMULATOR_REF"):
            self.assertRegex(versions, rf"(?m)^{name}=[0-9a-f]{{40}}$")
        self.assertRegex(versions, r"(?m)^LANGFUSE_CHART_SHA256=[0-9a-f]{64}$")
        for path in (ROOT / "deploy").glob("*.yaml"):
            for image in re.findall(r"image: (\S+)", path.read_text()):
                self.assertTrue(image.startswith("lab/") or "@sha256:" in image, image)

    def test_the_demo_image_installs_only_locked_python_packages(self):
        self.assertIn("pip install --no-cache-dir --require-hashes -r /app/requirements.lock",
                      (ROOT / "app/Dockerfile").read_text())

    def test_the_lock_holds_what_requirements_asks_for_and_nothing_else(self):
        source = "-r app/requirements.txt"
        packages = {}  # "name==version": what needs it, from uv's "# via" comments
        for entry in re.split(r"\n(?=\S+==)", (ROOT / "app/requirements.lock").read_text())[1:]:
            self.assertRegex(entry, r"--hash=sha256:[0-9a-f]{64}")
            packages[entry.split()[0]] = set(re.findall(r"-r \S+|[\w.-]+", entry.partition("# via")[2]))
        direct = {pin for pin, needed_by in packages.items() if source in needed_by}
        self.assertEqual(direct, set((ROOT / "app/requirements.txt").read_text().split()), "run make lock")
        names = {pin.split("==")[0] for pin in packages}
        for pin, needed_by in packages.items():
            self.assertTrue(needed_by, pin)
            self.assertLessEqual(needed_by - {source}, names, f"{pin} is left over: run make lock")


if __name__ == "__main__":
    unittest.main()
