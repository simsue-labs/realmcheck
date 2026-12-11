#!/usr/bin/env bash
# Seed realmcheck with three honest attestations, computed by the tool itself.
set -uo pipefail
cd /workspace/work/gnome_tavern
P=gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/realmcheck
DP='demo-pass-2026'
A=g198gf7ug9saujpduka8av5wr472julqtl8klwyy   # alice
B=g1ypm5jf6zfdym0r3xh0s470vpf5a65kk9hcnnxn   # bob

call() {
  local key=$1 fn=$2
  shift 2
  local args=()
  for x in "$@"; do args+=(-args "$x"); done
  printf '%s\n' "$DP" | timeout 200 ./bin/gnokey maketx call --home ./keys --insecure-password-stdin \
    -pkgpath "$P" -func "$fn" "${args[@]}" \
    -gas-fee 1000000ugnot -gas-wanted 30000000 -broadcast -chainid onyx-1 \
    -remote https://rpc.onyx.testnets.gno.land:443 "$key" 2>&1 \
    | grep -E "OK!|Error|Data:|GAS USED" | head -3
  sleep 4
}

echo "== sidequest (2 files, height 1784192)"
call alice Attest gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/sidequest 1784192 \
  5e9b4b4f57c6136963e2f0eb521fa3b96c5ff3bcac6e2bc76abb5bf291293b1e 2 "repo == chain, every file matched"

echo "== arbiter (2 files, height 1784361)"
call alice Attest gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/escrow/v2 1784361 \
  7b2f530d3c3d84d9b8f2f4d9b4062f36d96ff995c3f29cbfc139fb727e528eb3 2 "repo == chain, every file matched"

echo "== roundtab (8 files, height 1762579), posted by a second wallet"
call bob Attest gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/roundtab/v3 1762579 \
  3bf7d6a1d47d732f0214c33985196e7e0ef6d811940eae35167b3ceeb52436ab 8 "reviewed after the v3 fix"

echo "== state"
timeout 60 ./bin/gnokey query vm/qrender -remote https://rpc.onyx.testnets.gno.land:443 -data "$P:" 2>&1 | sed -n '/^data: /,$p' | sed '1s/^data: //'
