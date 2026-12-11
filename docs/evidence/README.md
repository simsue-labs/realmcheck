# Evidence

Everything here was produced by the tool in `../../realmcheck.py` against
**Onyx testnet** on **2026-12-12**. The `.txt` file is the captured stdout; the
`.png` is a render of that same text (`demo/evidence.py`), so the image cannot
say something the run did not.

| file | what it is |
| --- | --- |
| `pass-sidequest.txt` / `.png` | `sidequest` repository `HEAD` compared with package `gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/sidequest` (height 1784192): both files match, verdict PASS, exit 0 |
| `fail-tampered.txt` / `.png` | the same repository with **line 87 of `bounty.gno`** changed from `return id` to `return id + 1`: the tool names the file, the line and both spellings, verdict FAIL, exit 1 |

## Reproduce

```sh
# 0. the tool needs the Gno toolchain only for `gnokey query`; no key, no gas
git clone https://github.com/simsue-labs/sidequest && cd sidequest
PKG=gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/sidequest

# 1. the repository as published
python3 ../realmcheck.py --pkg $PKG --dir .          # verdict: PASS, exit 0

# 2. the same run with one edited line
sed -i '87s/return id$/return id + 1/' bounty.gno
python3 ../realmcheck.py --pkg $PKG --dir .          # verdict: FAIL, exit 1
```

The chain only holds what it was given: a reviewer can repeat step 1 at any
time and get the same files and the same digest
`5e9b4b4f57c6136963e2f0eb521fa3b96c5ff3bcac6e2bc76abb5bf291293b1e`. Step 2
changes nothing on chain — the tool reads the same stored bytes and compares
them with a different local copy, which is exactly the situation it detects.

## A note on the recorded live runs

`docs/live/` holds the first runs from 2026-12-11 against three other live
realms (`sidequest`, `escrow/v2` (Arbiter), `roundtab/v3`), including a tampered
copy of `sidequest` that failed on `bounty.gno` line 87. Those are the same
failure this directory reproduces today, so the pair above also re-validates
that earlier record rather than replacing it.
