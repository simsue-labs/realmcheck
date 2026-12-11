#!/usr/bin/env python3
"""realmcheck — check that a directory in your repository is what the Gno.land
node actually stores at a package path.

A Gno.land realm cannot be upgraded in place: a new version is a new deployment,
and gnoweb will happily show source that no repository contains. This tool
answers the question a reviewer actually has — "is the code I am reading the
code that runs?" — by asking the node for each file and comparing bytes.

    python3 realmcheck.py --pkg gno.land/r/g1…/sidequest --dir ./realm

Exit code 0 means every file matched, the module line agreed with the package
path, and the package is live on the node. Exit code 1 means at least one check
failed. Exit code 2 means the check could not run (no gnokey, no network), which
is an environment problem and not a verdict about the deployment.

Read-only: it queries vm/qfile, vm/qpkgmeta_json and vm/qpaths, needs no key and
spends no gas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

DEFAULT_REMOTE = "https://rpc.onyx.testnets.gno.land:443"


class ChainError(RuntimeError):
    """The node could not be asked, or answered with something unusable."""


class GnokeyChain:
    """Fetches files and package facts from a node with `gnokey query`."""

    def __init__(self, gnokey: str = "gnokey", remote: str = DEFAULT_REMOTE, timeout: int = 90):
        self.gnokey = gnokey
        self.remote = remote
        self.timeout = timeout

    def _query(self, path: str, data: str) -> str:
        try:
            out = subprocess.run(
                [self.gnokey, "query", "-remote", self.remote, "-data", data, path],
                capture_output=True, text=True, timeout=self.timeout,
            )
        except FileNotFoundError as exc:
            raise ChainError(f"'{self.gnokey}' is not on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise ChainError(f"{path} timed out after {self.timeout}s") from exc
        body = out.stdout
        # gnokey prints "height: N" then "data: <value>", and the value may span
        # lines. Drop the height header and the data prefix only.
        if body.startswith("height: "):
            body = body.split("\n", 1)[1] if "\n" in body else ""
        if body.startswith("data: "):
            body = body[len("data: "):]
        if out.returncode != 0 and not body.strip():
            raise ChainError((out.stderr or out.stdout).strip()[:400])
        return body.replace("\r\n", "\n")

    def file(self, pkgpath: str, name: str) -> str | None:
        """The file as the node stores it, or None when the node has no such file."""
        body = self._query("vm/qfile", f"{pkgpath}/{name}")
        if body.strip() in ("", '""') or "not found" in body.lower()[:200]:
            return None
        if body.startswith('"') and body.rstrip().endswith('"'):
            try:
                return json.loads(body.rstrip())
            except json.JSONDecodeError:
                pass
        return body

    def meta(self, pkgpath: str) -> dict:
        body = self._query("vm/qpkgmeta_json", pkgpath).strip()
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise ChainError(f"package metadata was not JSON: {body[:200]}") from exc


class DirChain:
    """A directory standing in for a node, so the comparison itself is testable."""

    def __init__(self, root: str, status: str = "live"):
        self.root = root
        self.status = status

    def file(self, pkgpath: str, name: str) -> str | None:
        path = os.path.join(self.root, name)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def meta(self, pkgpath: str) -> dict:
        return {"path": pkgpath, "status": self.status}


def normalise(text: str) -> str:
    """Compare content, not the transport: one trailing newline is not a change."""
    return text.replace("\r\n", "\n").rstrip("\n")


def module_line(directory: str) -> str | None:
    path = os.path.join(directory, "gnomod.toml")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("module"):
                _, _, value = line.partition("=")
                return value.strip().strip('"')
    return None


def realm_files(directory: str) -> list[str]:
    """The files that make up the package: .gno sources, never tests or scripts."""
    names = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".gno") and not name.endswith("_test.gno"):
            names.append(name)
    return names


def digest(directory: str) -> tuple[str, int]:
    """sha256 over the package files in name order: "name\n<bytes>\n" each.

    This is the number an attestation on chain records, so it can be recomputed
    by anyone from the repository alone.
    """
    h = hashlib.sha256()
    names = realm_files(directory)
    for name in names:
        h.update(name.encode())
        h.update(b"\n")
        with open(os.path.join(directory, name), "rb") as fh:
            h.update(fh.read())
        h.update(b"\n")
    return h.hexdigest(), len(names)


def check(chain, pkgpath: str, directory: str) -> dict:
    report: dict = {"pkg": pkgpath, "dir": directory, "files": [], "problems": []}

    if not os.path.isdir(directory):
        report["problems"].append(f"no such directory: {directory}")
        report["verdict"] = "FAIL"
        return report

    names = realm_files(directory)
    if not names:
        report["problems"].append("the directory holds no .gno source files")
        report["verdict"] = "FAIL"
        return report

    module = module_line(directory)
    report["module"] = module
    if module is not None:
        # A deployment rewrites the module line to the login address that owns
        # the package, so the address part may differ from the repository's
        # canonical line. What must agree is the package name at the end; the
        # address difference is reported as a note, not as a failure.
        module_name = module.rstrip("/").split("/")[-1]
        # .../r/<address>/<name>[/vN]: the name is the segment after the address,
        # and a trailing version is not part of it.
        parts = pkgpath.rstrip("/").split("/")
        pkg_name = parts[-2] if len(parts) >= 2 and parts[-1][:1] == "v" and parts[-1][1:].isdigit() else parts[-1]
        if module_name != pkg_name:
            report["problems"].append(
                f"gnomod.toml names the package '{module_name}', but the package path ends '{pkg_name}'")
        elif module != pkgpath:
            report["module_note"] = f"deployed under {pkgpath} (gnomod.toml carries {module})"

    # A node that cannot answer the metadata query still answers vm/qfile, and a
    # reviewer's first question is about the source bytes. So the metadata
    # failure is recorded as a problem but does not stop the file comparison:
    # the run fails either way, yet it still says which file differs instead of
    # only that the node was unhelpful.
    try:
        meta = chain.meta(pkgpath)
    except ChainError as exc:
        report["problems"].append(f"package metadata unavailable: {exc}")
        report["status"] = None
    else:
        report["status"] = meta.get("status", "?")
        report["height"] = meta.get("height")
        if report["status"] not in ("live", "active"):
            report["problems"].append(
                f"package status is '{report['status']}' — a new package is parked until"
                " an approver enables it")

    for name in names:
        with open(os.path.join(directory, name), encoding="utf-8") as fh:
            local = fh.read()
        try:
            remote = chain.file(pkgpath, name)
        except ChainError as exc:
            report["files"].append({"name": name, "result": "unavailable", "detail": str(exc)})
            report["problems"].append(f"{name}: could not be fetched ({exc})")
            continue
        if remote is None:
            report["files"].append({"name": name, "result": "missing"})
            report["problems"].append(f"{name}: this repository has it, the node does not")
        elif normalise(local) == normalise(remote):
            report["files"].append({"name": name, "result": "match"})
        else:
            report["files"].append({
                "name": name, "result": "differs",
                "detail": first_difference(local, remote),
            })
            report["problems"].append(f"{name}: differs from the deployed file")

    report["digest"], report["file_count"] = digest(directory)
    report["verdict"] = "PASS" if not report["problems"] else "FAIL"
    return report


def first_difference(local: str, remote: str) -> str:
    a, b = normalise(local).split("\n"), normalise(remote).split("\n")
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            return f"line {i + 1}: repo {a[i][:70]!r} · chain {b[i][:70]!r}"
    return f"line {min(len(a), len(b)) + 1}: one file ends early ({len(a)} vs {len(b)} lines)"


def render(report: dict, colour: bool = True) -> str:
    green = "\033[32m" if colour else ""
    red = "\033[31m" if colour else ""
    dim = "\033[2m" if colour else ""
    off = "\033[0m" if colour else ""
    ok = f"{green}ok{off}"
    bad = f"{red}FAIL{off}"

    out = [f"realmcheck · {report['pkg']}", f"{dim}repository: {report['dir']}{off}", ""]
    if "module" in report:
        out.append(f"  module line      {report['module'] or '(none)'}")
    if report.get("module_note"):
        out.append(f"  {dim}{report['module_note']}{off}")
    if report.get("status"):
        out.append(f"  package status   {report['status']}")
    elif "status" in report:
        out.append(f"  {dim}package status   could not be read{off}")
    if "height" in report:
        out.append(f"  deployed at      height {report['height']}")
    if "digest" in report:
        out.append(f"  digest           {report['digest']}")
    out.append("")
    for f in report["files"]:
        mark = {"match": ok, "differs": bad, "missing": bad, "unavailable": bad}[f["result"]]
        out.append(f"  {mark:<14} {f['name']}")
        if f.get("detail"):
            out.append(f"                 {dim}{f['detail']}{off}")
    out.append("")
    if report["problems"]:
        for p in report["problems"]:
            out.append(f"  {red}-{off} {p}")
        out.append("")
    verdict = f"{green}PASS{off}" if report["verdict"] == "PASS" else f"{red}FAIL{off}"
    out.append(f"verdict: {verdict}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="realmcheck",
        description="Compare a repository directory with the package a Gno.land node stores.")
    ap.add_argument("--pkg", help="package path, e.g. gno.land/r/g1…/sidequest (not needed with --digest)")
    ap.add_argument("--dir", required=True, help="directory holding the .gno files and gnomod.toml")
    ap.add_argument("--remote", default=DEFAULT_REMOTE, help=f"RPC endpoint (default {DEFAULT_REMOTE})")
    ap.add_argument("--gnokey", default=os.environ.get("GNOKEY", "gnokey"), help="gnokey binary")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--digest", action="store_true",
                    help="print only the sha256 digest of the package files and how many there are")
    ap.add_argument("--no-colour", action="store_true", help="no ANSI colour")
    args = ap.parse_args(argv)

    if args.digest:
        if not os.path.isdir(args.dir):
            print(f"realmcheck: no such directory: {args.dir}", file=sys.stderr)
            return 2
        value, count = digest(args.dir)
        print(f"{value} {count}")
        return 0

    if shutil.which(args.gnokey) is None:
        print(f"realmcheck: '{args.gnokey}' is not on PATH, so nothing was queried.\n"
              "This says nothing about the deployment. Install the Gno toolchain or pass --gnokey.",
              file=sys.stderr)
        return 2

    if not args.pkg:
        ap.error("--pkg is required unless --digest is used")

    chain = GnokeyChain(args.gnokey, args.remote)
    try:
        report = check(chain, args.pkg, args.dir)
    except ChainError as exc:
        print(f"realmcheck: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render(report, colour=not args.no_colour))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
