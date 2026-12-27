import base64
import hashlib
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = "curl docker helm kind kubectl openssl python3 shasum ruff shellcheck yamllint".split()


class Prereqs(unittest.TestCase):
    """Run prereqs.sh with a PATH that holds nothing but stub tools."""

    def prereqs(self, stubs=None, args=()):
        stubs = {**dict.fromkeys(TOOLS, "exit 0"), "docker": self.docker(), **(stubs or {})}
        with tempfile.TemporaryDirectory() as path:
            ok = Path(path, "ok")
            ok.write_text("#!/bin/bash\n")
            ok.chmod(0o755)
            for name, body in stubs.items():
                if body == "exit 0":
                    Path(path, name).symlink_to(ok)
                elif body is not None:
                    stub = Path(path, name)
                    stub.write_text(f"#!/bin/bash\n{body}\n")
                    stub.chmod(0o755)
            return subprocess.run(["/bin/bash", ROOT / "scripts/prereqs.sh", *args],
                                  env={"PATH": path}, text=True, capture_output=True)

    @staticmethod
    def docker(info="echo 9000000000", buildx="exit 0"):
        return f'case "$1" in info) {info} ;; buildx) {buildx} ;; esac'

    def test_all_present(self):
        result = self.prereqs()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotRegex(result.stdout, "FAIL|WARN")

    def test_each_required_tool_missing_or_broken(self):
        for tool in TOOLS[:8]:
            for body in (None, "exit 1"):
                with self.subTest(tool=tool, body=body):
                    result = self.prereqs({tool: body})
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(f"FAIL {tool} ", result.stdout)
                    self.assertEqual(result.stderr, "")

    def test_reports_every_problem_at_once(self):
        output = self.prereqs(dict.fromkeys(TOOLS)).stdout
        self.assertEqual(output.count("FAIL"), 8)

    def test_hints_use_an_installed_manager(self):
        self.assertIn("kind: brew install kind", self.prereqs({"kind": None, "brew": "exit 0"}).stdout)
        self.assertIn("kind: mise use --global kind",
                      self.prereqs({"kind": None, "brew": "exit 0", "mise": "exit 0"}).stdout)

    def test_missing_optional_tool_only_warns(self):
        result = self.prereqs({"yamllint": None})
        self.assertEqual(result.returncode, 0)
        self.assertIn("WARN yamllint", result.stdout)

    def test_docker_daemon_down(self):
        # Docker prints 0 to stdout when it cannot reach the daemon.
        for info in ("exit 1", "echo 0", "echo 0; exit 1"):
            result = self.prereqs({"docker": self.docker(info)})
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL docker daemon", result.stdout)

    def test_docker_without_buildx(self):
        self.assertIn("FAIL docker buildx", self.prereqs({"docker": self.docker(buildx="exit 1")}).stdout)

    def test_low_memory_only_warns(self):
        result = self.prereqs({"docker": self.docker("echo 4000000000")})
        self.assertEqual(result.returncode, 0)
        self.assertIn("WARN docker memory", result.stdout)

    def test_arguments(self):
        self.assertIn("Usage:", self.prereqs(args=["--help"]).stdout)
        self.assertEqual(self.prereqs(args=["--nope"]).returncode, 2)


class Up(unittest.TestCase):
    """Run up.sh against a stub kind that records what it was asked to do."""

    def up(self, clusters):
        with tempfile.TemporaryDirectory() as path:
            listing = "; sleep 0.2; ".join(f"echo {name}" for name in clusters) or "true"
            kind = Path(path, "kind")
            kind.write_text(f'#!/bin/bash\ncase "$1 $2" in\n"get clusters") {listing} ;;\n'
                            f'*) echo "$1" >> "{path}/calls" ;;\nesac\n')
            kind.chmod(0o755)
            result = subprocess.run(["/bin/bash", ROOT / "scripts/up.sh"], text=True, capture_output=True,
                                    env={"PATH": f"{path}:/usr/bin:/bin"})
            calls = Path(path, "calls")
            return result, calls.read_text().split() if calls.exists() else []

    def test_an_existing_cluster_is_reused_however_many_clusters_kind_lists(self):
        # Listed first, with more to come: a reader that stops at the first
        # match kills kind with SIGPIPE, and pipefail then reports no match.
        for clusters in (["langfuse-apim-foundry"], ["langfuse-apim-foundry", "other", "another"],
                         ["other", "langfuse-apim-foundry"]):
            with self.subTest(clusters=clusters):
                result, calls = self.up(clusters)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls, ["export"])

    def test_a_missing_cluster_is_created(self):
        for clusters in ([], ["other"], ["langfuse-apim-foundry-2"]):
            with self.subTest(clusters=clusters):
                result, calls = self.up(clusters)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls, ["create"])


class Install(unittest.TestCase):
    """Run install.sh in a copy of the repository, up to the point where helm is given the chart."""

    def test_an_interrupted_chart_download_is_not_reused(self):
        with tempfile.TemporaryDirectory() as path:
            repo, bin_dir = Path(path, "repo"), Path(path, "bin")
            (repo / "scripts").mkdir(parents=True)
            bin_dir.mkdir()
            for name in ("install.sh", "common.sh"):
                shutil.copy(ROOT / "scripts" / name, repo / "scripts")
            digest = hashlib.sha256(b"whole chart").hexdigest()
            (repo / "versions.env").write_text(f"LANGFUSE_CHART_VERSION=1.2.3\nLANGFUSE_CHART_SHA256={digest}\n")
            stubs = {
                repo / "scripts/secrets.sh": "exit 0",
                bin_dir / "kubectl": "exit 0",
                bin_dir / "curl": 'while [[ "$1" != -o ]]; do shift; done\n'
                                  'printf %s "$CURL_BODY" > "$2"; exit "$CURL_STATUS"',
                # Exit 42: the chart was accepted, and the rest needs a cluster.
                bin_dir / "helm": f'cat "$6" > "{path}/installed"; exit 42',
            }
            for stub, body in stubs.items():
                stub.write_text(f"#!/bin/bash\n{body}\n")
                stub.chmod(0o755)

            def install(body, status):
                return subprocess.run(["/bin/bash", repo / "scripts/install.sh"], text=True, capture_output=True,
                                      env={"PATH": f"{bin_dir}:/usr/bin:/bin", "CURL_BODY": body,
                                           "CURL_STATUS": str(status)})

            self.assertEqual(install("whole", 18).returncode, 18)
            cached = repo / ".cache/langfuse-stack-1.2.3.tgz"
            for before in (None, "", "whole", "another chart"):  # as an older install.sh could leave it
                with self.subTest(cached=before):
                    if before is not None:
                        cached.write_text(before)
                    result = install("whole chart", 0)
                    self.assertEqual(result.returncode, 42, result.stdout + result.stderr)
                    self.assertEqual(Path(path, "installed").read_text(), "whole chart")
            # Whole and cached: curl would fail, but is not called.
            self.assertEqual(install("", 18).returncode, 42)

            cached.write_text("whole")
            Path(path, "installed").write_text("nothing")
            result = install("not the chart", 0)
            self.assertEqual(result.returncode, 1)
            self.assertIn("LANGFUSE_CHART_SHA256", result.stderr)
            self.assertEqual(Path(path, "installed").read_text(), "nothing")


class Secrets(unittest.TestCase):
    """Run secrets.sh against a stub kubectl that keeps what it was asked to create."""

    def secrets(self, existing=""):
        with tempfile.TemporaryDirectory() as path:
            kubectl = Path(path, "kubectl")
            kubectl.write_text(f"""#!/bin/bash
case "$5" in
get) if [[ "$*" == *init-project-secret-key* ]]; then printf %s '{existing}'; fi ;;
create) cp -R "${{9#--from-file=}}" "{path}/$8" ;;
*) cat >/dev/null ;;
esac
""")
            kubectl.chmod(0o755)
            result = subprocess.run(["/bin/bash", ROOT / "scripts/secrets.sh"], text=True, capture_output=True,
                                    env={"PATH": f"{path}:/usr/bin:/bin"})
            return result, {f"{file.parent.name}/{file.name}": file.read_text() for file in Path(path).glob("*/*")}

    def test_the_project_secret_key_has_the_prefix_langfuse_requires(self):
        result, created = self.secrets()
        self.assertEqual(result.returncode, 0, result.stderr)
        key = created["langfuse-runtime/init-project-secret-key"]
        self.assertRegex(key, r"^sk-lf-[0-9a-f]{64}$")
        self.assertRegex(created["langfuse-runtime/salt"], r"^[0-9a-f]{64}$")
        basic = created["langfuse-otlp-auth/basic-auth"].removeprefix("Basic ")
        self.assertEqual(base64.b64decode(basic).decode(), f"pk-lf-demo:{key}")

    def test_an_existing_key_is_kept(self):
        result, created = self.secrets("sk-lf-existing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(created["langfuse-runtime/init-project-secret-key"], "sk-lf-existing")

    def test_an_existing_key_without_the_prefix_is_refused(self):
        result, created = self.secrets("0123abcd")
        self.assertEqual(result.returncode, 1)
        self.assertIn("must start with sk-lf-", result.stderr)
        self.assertEqual(created, {})


class Makefile(unittest.TestCase):
    phony = re.search(r"^\.PHONY: (.*)$", (ROOT / "Makefile").read_text(), re.M)[1].split()

    def make(self, *args):
        return subprocess.run(["make", "-C", ROOT, "--no-print-directory", *args], text=True, capture_output=True)

    def test_help_is_the_default_and_lists_every_target_sorted(self):
        output = self.make().stdout
        self.assertEqual(output, self.make("help").stdout)
        self.assertEqual(re.findall(r"^  make (\S+)", output, re.M), sorted(self.phony))

    def test_readme_lists_every_target_sorted(self):
        table = re.findall(r"^\| `make (\S+)` \|", (ROOT / "README.md").read_text(), re.M)
        self.assertEqual(table, sorted(self.phony))

    def test_unknown_target(self):
        result = self.make("nope")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("make help", result.stderr)


if __name__ == "__main__":
    unittest.main()
