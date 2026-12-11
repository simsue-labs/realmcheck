#!/usr/bin/env python3
"""Tests for realmcheck's comparison, using a directory as a stand-in node."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import realmcheck  # noqa: E402

PKG = "gno.land/r/g1example/example"


class Repo:
    """A throwaway repository directory and a stand-in chain holding the same files."""

    def __init__(self, files=None, module=PKG, status="live"):
        self.root = tempfile.mkdtemp()
        self.repo = os.path.join(self.root, "repo")
        self.chain = os.path.join(self.root, "chain")
        os.makedirs(self.repo)
        os.makedirs(self.chain)
        if module is not None:
            with open(os.path.join(self.repo, "gnomod.toml"), "w") as fh:
                fh.write(f'module = "{module}"\ngno = "0.9"\n')
        for name, text in (files or {}).items():
            self.write(name, text)
        self.status = status

    def write(self, name, text, chain=None):
        with open(os.path.join(self.repo, name), "w") as fh:
            fh.write(text)
        with open(os.path.join(self.chain, name), "w") as fh:
            fh.write(text if chain is None else chain)

    def run(self, pkg=PKG):
        return realmcheck.check(realmcheck.DirChain(self.chain, self.status), pkg, self.repo)


class ComparisonTests(unittest.TestCase):
    def test_identical_files_pass(self):
        r = Repo({"a.gno": "package a\n", "b.gno": "package a\n// b\n"})
        report = r.run()
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual([f["result"] for f in report["files"]], ["match", "match"])

    def test_one_changed_line_fails_and_names_the_line(self):
        r = Repo({"a.gno": "package a\n\nfunc F() int { return 1 }\n"},
                 module=None)
        r.write("a.gno", "package a\n\nfunc F() int { return 1 }\n",
                chain="package a\n\nfunc F() int { return 2 }\n")
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertIn("line 3", report["files"][0]["detail"])
        self.assertIn("return 2", report["problems"][0] + report["files"][0]["detail"])

    def test_trailing_newline_alone_is_not_a_change(self):
        r = Repo({"a.gno": "package a\n"}, module=None)
        r.write("a.gno", "package a\n", chain="package a")
        self.assertEqual(r.run()["verdict"], "PASS")

    def test_file_in_repo_but_not_on_chain_fails(self):
        r = Repo({"a.gno": "package a\n", "b.gno": "package a\n// b\n"}, module=None)
        os.remove(os.path.join(r.chain, "b.gno"))
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertIn("missing", [f["result"] for f in report["files"]])

    def test_tests_are_not_part_of_the_package(self):
        r = Repo({"a.gno": "package a\n", "a_test.gno": "package a\n// test\n"}, module=None)
        os.remove(os.path.join(r.chain, "a_test.gno"))
        report = r.run()
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual([f["name"] for f in report["files"]], ["a.gno"])

    def test_module_line_must_agree_with_the_package_path(self):
        r = Repo({"a.gno": "package a\n"}, module="gno.land/r/g1other/thing")
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertTrue(any("gnomod.toml names the package" in p for p in report["problems"]))

    def test_address_part_of_the_module_line_is_a_note_not_a_failure(self):
        # A deployment rewrites module to the owning login address; the repo keeps
        # its canonical line. Same package name, different address: still a pass.
        r = Repo({"a.gno": "package a\n"}, module="gno.land/r/g1simsue/example")
        report = r.run(pkg="gno.land/r/g1other/example")
        self.assertEqual(report["verdict"], "PASS")
        self.assertIn("deployed under", report["module_note"])

    def test_versioned_deployment_keeps_the_package_name(self):
        # .../example/v2 is the same package name as .../example: a version is
        # a new deployment, not a new package.
        r = Repo({"a.gno": "package a\n"}, module="gno.land/r/g1example/example")
        self.assertEqual(r.run(pkg="gno.land/r/g1example/example/v2")["verdict"], "PASS")

    def test_different_package_name_fails(self):
        r = Repo({"a.gno": "package a\n"}, module="gno.land/r/g1example/thing")
        report = r.run(pkg="gno.land/r/g1example/example")
        self.assertEqual(report["verdict"], "FAIL")

    def test_inert_package_fails_even_when_bytes_match(self):
        r = Repo({"a.gno": "package a\n"}, module=None, status="inert")
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertTrue(any("parked" in p for p in report["problems"]))

    def test_empty_directory_fails_with_a_reason(self):
        r = Repo({}, module=None)
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        self.assertIn("no .gno source files", report["problems"][0])

    def test_rendered_report_states_the_verdict(self):
        r = Repo({"a.gno": "package a\n"})
        text = realmcheck.render(r.run(), colour=False)
        self.assertIn("verdict: PASS", text)
        self.assertIn("height", text)

    def test_json_report_is_serialisable(self):
        import json
        r = Repo({"a.gno": "package a\n"})
        json.dumps(r.run())

    def test_metadata_failure_still_compares_the_files(self):
        """A flaky node does not cost the reviewer the file-by-file verdict."""
        class NoMetadata(Repo):
            def run(self, pkg=PKG):
                class Chain(realmcheck.DirChain):
                    def meta(self, pkgpath):
                        raise realmcheck.ChainError("context deadline exceeded")
                return realmcheck.check(Chain(self.chain, "live"), pkg, self.repo)

        r = NoMetadata({"a.gno": "package a\n", "b.gno": "package b\n"})
        r.write("b.gno", "package b\n\n// local only\n", chain="package b\n")
        report = r.run()
        self.assertEqual(report["verdict"], "FAIL")
        results = {f["name"]: f["result"] for f in report["files"]}
        self.assertEqual(results, {"a.gno": "match", "b.gno": "differs"})
        self.assertTrue(any("metadata unavailable" in p for p in report["problems"]))
        text = realmcheck.render(report, colour=False)
        self.assertIn("could not be read", text)
        self.assertNotIn("package status   ?", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
