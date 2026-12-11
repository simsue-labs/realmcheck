# Realmcheck — is the code on gnoweb the code in your repository?

[![gno test](https://github.com/simsue-labs/realmcheck/actions/workflows/test.yml/badge.svg)](https://github.com/simsue-labs/realmcheck/actions/workflows/test.yml)


A Gno.land realm cannot be upgraded in place. A new version is a new deployment,
so the same package name can be deployed again with different code, gnoweb will
dutifully render whatever the chain stores, and a reviewer has no way to tell by
looking whether the repository they were handed is the code that runs.

Realmcheck answers that question by asking the node for the package itself and
comparing it with a directory in the repository, byte for byte.

```
$ realmcheck --pkg gno.land/r/g1clg66…/roundtab/v3 --dir .
realmcheck · gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/roundtab/v3
repository: .

  module line      gno.land/r/simsue/roundtab
  deployed under gno.land/r/g1clg66…/roundtab/v3 (gnomod.toml carries gno.land/r/simsue/roundtab)
  package status   live
  deployed at      height 1762579

  ok             api.gno
  ok             balances.gno
  ok             ledger.gno
  ok             receipt.gno
  ok             render.gno
  ok             roundtab.gno
  ok             state.gno

verdict: PASS
```

Measured against three live Onyx realms on 2026-12-11 (outputs in
[`docs/live/`](docs/live/)): `sidequest`, `escrow/v2` (Arbiter) and
`roundtab/v3` all pass. The same run against a copy with one changed line says:

```
  FAIL           bounty.gno
                 line 87: repo 'return id + 1' · chain 'return id'
verdict: FAIL
```

## Evidence, not a promise

Two runs captured on 2026-12-12 against Onyx testnet, `sidequest` at height
1784192. The images are renders of the tool's own output; the text they were
made from is committed next to them and the command to repeat each one is in
[`docs/evidence/`](docs/evidence/).

| the repository is the deployed package | one line changed in the repository |
| --- | --- |
| ![pass](docs/evidence/pass-sidequest.png) | ![fail](docs/evidence/fail-tampered.png) |

The second run is the same realm and the same tool: only line 87 of
`bounty.gno` was edited from `return id` to `return id + 1`. It exits 1 and
names the file, the line and both spellings. That is the only thing that
distinguishes a deployment you can vouch for from one you cannot — and it is
what this tool exists to say out loud.

When the node cannot answer the metadata query, the run still compares every
file and reports `package status could not be read` instead of stopping at the
first timeout. A flaky RPC then costs the reviewer the height, not the answer.

## What it checks

| check | how | why it matters |
| --- | --- | --- |
| source, file by file | `vm/qfile` for each `.gno` source, compared with the repository's file | this is what "the code you are reading is the code I deployed" means |
| package name | the name segment of `gnomod.toml` against the package path | a renamed copy deploys fine and is a different package |
| package status | `vm/qpkgmeta_json` | Onyx parks new packages as `inert` until an approver enables them; an `inert` package looks deployed and runs nothing |
| deployment height | the same metadata | a receipt for the exact deployment being reviewed |

Tests (`*_test.gno`) are not part of the package, so they are not compared; the
tool says what it compared rather than implying more.

## What it deliberately does not do

- It does not list files that exist on the node but not in the repository. The
  comparison is "every file in this directory is the deployed one", which is the
  question a reviewer asks.
- It does not trust the rendered page: rendering is a program, and a realm can
  render anything. Only the stored source is evidence.
- It does not prove a deployment is the *latest* one. A realm with the same name
  can be redeployed by its owner; the height in the report is what ties the check
  to one deployment.

## The public record — `realmcheck` realm on Onyx

A check is only useful if someone else can see it happened. `realmcheck.gno` is a
small realm that keeps attestations on chain: who checked which package, at which
deployment height, the sha256 digest of the files they compared, and how many
files that was.

| what | where |
| --- | --- |
| realm | `gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/realmcheck` |
| web | https://onyx.testnets.gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/realmcheck |
| deploy | height **1,784,653**, status `live` |
| call | `Attest(pkg, height, digest, files, note)` — any wallet; the caller is the attester |

Three attestations are on it, posted by two different wallets, one per realm this
repository was measured against (`docs/live/attestations.txt` is the page as
rendered):

| id | package | height | files | attester |
| --- | --- | --- | --- | --- |
| 1 | `…/sidequest` | 1,784,192 | 2 | g198gf7u…lwyy |
| 2 | `…/escrow/v2` (Arbiter) | 1,784,361 | 2 | g198gf7u…lwyy |
| 3 | `…/roundtab/v3` | 1,762,579 | 8 | g1ypm5jf…nnxn |

The realm does not verify anything itself: a realm cannot read another package's
source, and a "verifier realm" that claimed to would be the same trust problem
moved one step. It records the claim with the exact digest so anyone can repeat
the check and compare — `realmcheck --digest --dir <repo>` prints the same
number, offline, without a node.

## Install and run

Python 3.10+ and the `gnokey` binary from [gnolang/gno](https://github.com/gnolang/gno)
(v1.8.1 or newer). Read-only: no key, no gas, no transaction.

```
git clone https://github.com/simsue-labs/realmcheck && cd realmcheck
python3 realmcheck.py --pkg gno.land/r/<address>/<name>[/vN] --dir path/to/realm
```

Options: `--remote` (default `https://rpc.onyx.testnets.gno.land:443`),
`--gnokey` (default `gnokey`, or `$GNOKEY`), `--json`, `--no-colour`.

Exit codes: `0` every file matched and the package is live, `1` at least one
check failed, `2` the check could not run (no `gnokey`, no network) — an
environment problem is not a verdict about the deployment.

## One nuance worth knowing

A deployment rewrites the module line to the login address that owns the
package, so a repository that keeps its canonical `module = "gno.land/r/<name>/…"`
will always differ from the deployed path in the address segment. Realmcheck
compares the package *name* and reports the address difference as a note; a
name mismatch fails. A versioned path (`…/name/v2`) keeps the package name.

## Tests

```
$ python3 -m unittest discover -s tests -v
Ran 14 tests
OK
```

Fourteen tool tests drive the comparison through a directory standing in for a node:
identical files pass, one changed line fails and names the line, a trailing
newline alone is not a change, a file the repository has and the node does not
is reported as missing, tests are excluded, a package-name mismatch fails, a
versioned path keeps the name, an `inert` package fails even when the bytes
match, an empty directory fails with a reason, and the rendered and JSON reports
carry the verdict.

## Layout

```
realmcheck.py           the tool: chain client, comparison, digest, report, CLI
realmcheck.gno          the attestation realm that keeps checks on chain
realmcheck_test.gno     11 tests for the realm's rules and rendering
gnomod.toml             module gno.land/r/simsue/realmcheck
scripts/seed.sh         the three attestations above, through the demo keys
tests/                  14 tool tests, with a directory standing in for a node
docs/live/              the live runs, the tampered run, and the rendered record
index.html              landing page for GitHub Pages
demo/                   the clip: what the tool prints, read from the runs above
```

The realm has its own eleven tests (`gno test .`), covering storage and digest
normalisation, both path rules, the height, digest, file-count and note bounds,
the 200-record bound, and the three render paths.

MIT.
