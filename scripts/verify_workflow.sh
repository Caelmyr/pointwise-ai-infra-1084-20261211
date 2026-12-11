#!/usr/bin/env bash
# Reproducible end-to-end verification for the repaired Seatweave workflow.
#
# It builds two *independent, uninstalled* copies of the standard-library-only
# package in fresh working directories, then drives capture -> project ->
# publish -> install -> route -> export through the real CLI and HTTP desk in
# each copy.  No site-packages, no shared bytecode, no shared journal.
#
# Run from the repository root:
#   bash scripts/verify_workflow.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${SEATWEAVE_VERIFY_DIR:-$(mktemp -d)}"
PY="${PYTHON:-python3}"
mkdir -p "$WORK"
echo "verification workspace: $WORK"

copy_lib() {  # $1 destination copy
    local dest="$WORK/$1"
    mkdir -p "$dest/run"
    cp -R "$ROOT/src" "$dest/src"
    cp -R "$ROOT/samples" "$dest/samples"
}

copy_lib copy-a
copy_lib copy-b

# Isolated interpreters (-I) ignore PYTHONPATH, so the uninstalled copy is
# exposed through an explicit sys.path bootstrap; no site-packages are used.
cli() {  # $1 copy, rest: seatweave arguments (db is the copy's own journal)
    local copy="$1"; shift
    ( cd "$WORK/$copy/run" && PYTHONDONTWRITEBYTECODE=1 "$PY" -I -c '
import sys
sys.path.insert(0, sys.argv[1])
sys.argv = ["seatweave", *sys.argv[2:]]
from seatweave.__main__ import main
raise SystemExit(main())
' "$WORK/$copy/src" --db "journal-$copy.sqlite" "$@" )
}

fail() { echo "VERIFY FAILED: $*" >&2; exit 1; }
[ "$(find "$WORK/copy-a/src" "$WORK/copy-b/src" -name '*.py' -type f | wc -l)" -ge 20 ] || fail "copies missing"

echo
echo '=== 1. whole-ticket reduction is independent of packetization (copy-a) ==='
cli copy-a boot   "$WORK/copy-a/samples/rack.json" >/dev/null
for ticket in whole split repacked; do
    cli copy-a capture "$WORK/copy-a/samples/$ticket.json" >/dev/null
done
A_NEAR=$(cli copy-a publish seam bench --mode nearest)
A_WARM=$(cli copy-a publish seam bench --mode warm)
cli copy-b boot "$WORK/copy-b/samples/rack.json" >/dev/null
for ticket in whole split repacked; do
    cli copy-b capture "$WORK/copy-b/samples/$ticket.json" >/dev/null
done
B_NEAR=$(cli copy-b publish seam bench --mode nearest)
B_WARM=$(cli copy-b publish seam bench --mode warm)

extract() {  # usage: extract "['a']['b']"  reads JSON on stdin
    "$PY" -I -c '
import json,re,sys
value = json.load(sys.stdin)
for key in re.findall(r"\[.([^]]+?).\]", sys.argv[1]):
    value = value[key]
print(json.dumps(value) if isinstance(value,(dict,list)) else value)
' "$1"
}
A_NEAR_CARD=$(printf '%s' "$A_NEAR" | extract "['card']['card']")
B_NEAR_CARD=$(printf '%s' "$B_NEAR" | extract "['card']['card']")
A_WARM_CARD=$(printf '%s' "$A_WARM" | extract "['card']['card']")
B_WARM_CARD=$(printf '%s' "$B_WARM" | extract "['card']['card']")
[ "$A_NEAR_CARD" = "$B_NEAR_CARD" ] || fail "nearest card differs between independent libraries"
[ "$A_WARM_CARD" = "$B_WARM_CARD" ] || fail "warm card differs between independent libraries"
[ "$A_NEAR_CARD" != "$A_WARM_CARD" ] || fail "one publish must seal exactly one objective"
echo "nearest card (both copies): $A_NEAR_CARD"
echo "warm    card (both copies): $A_WARM_CARD"

A_NEAR_GRID=$(printf '%s' "$A_NEAR" | extract "['card']['grid']")
A_WARM_GRID=$(printf '%s' "$A_WARM" | extract "['card']['grid']")
[ "$A_NEAR_GRID" = '{"copper": {"north": 1, "south": 0}, "linen": {"north": 0, "south": 1}}' ] \
    || fail "nearest grid is not the positive diagonal"
[ "$A_WARM_GRID" = '{"copper": {"north": 0, "south": 1}, "linen": {"north": 1, "south": 0}}' ] \
    || fail "warm grid is not the anti-diagonal"
[ "$(printf '%s' "$A_NEAR" | extract "['quality']['absolute_error']")" = "2/5" ] || fail "nearest error"
[ "$(printf '%s' "$A_WARM" | extract "['quality']['absolute_error']")" = "18/5" ] || fail "warm error"

# evidence identity is logical: transport chunks are not the identity
SRC_DIGESTS=$(for t in whole split repacked; do cli copy-a evidence seam | extract "['source']"; done | sort -u | wc -l)
[ "$SRC_DIGESTS" = "1" ] || fail "packetization changed the logical source digest"

echo
echo '=== 2. no feasible matrix means no card, no install ==='
cli copy-a capture "$WORK/copy-a/samples/impossible.json" >/dev/null
if cli copy-a publish no-fill bench 2>"$WORK/impossible.err"; then
    fail "infeasible ticket was published"
fi
grep -q 'integral cell or quota' "$WORK/impossible.err" || fail "unexpected infeasibility error"
echo "infeasible publish refused: $(cat "$WORK/impossible.err")"

echo
echo '=== 3. full warm rack: warm objective keeps both first requests hot (copy-a) ==='
cli copy-a install bench "$A_WARM_CARD" >/dev/null
W1=$(cli copy-a route bench copper copper-first | extract "['route']")
W2=$(cli copy-a route bench linen linen-first | extract "['route']")
[ "$(printf '%s' "$W1" | extract "['expert']")" = "south" ] || fail "copper did not stay on south"
[ "$(printf '%s' "$W2" | extract "['expert']")" = "north" ] || fail "linen did not stay on north"
[ "$(printf '%s' "$W1" | extract "['cache_hit']")" = "True" ] || fail "copper lost its warm seat"
[ "$(printf '%s' "$W2" | extract "['cache_hit']")" = "True" ] || fail "linen lost its warm seat"
W1_REPLAY=$(cli copy-a route bench copper copper-first | extract "['route']")
[ "$W1_REPLAY" = "$W1" ] || fail "replay changed the copper receipt"
cli copy-a export bench >"$WORK/export-warm.json"
[ "$(extract "['warm']" <"$WORK/export-warm.json")" = "2" ] || fail "warm export accounting"

echo
echo '=== 4. full swap on a fully occupied rack needs no spare seat (copy-b, fixed ticket) ==='
cli copy-b capture "$WORK/copy-b/samples/control.json" >/dev/null
FIXED=$(cli copy-b publish fixed bench --mode nearest)
FIXED_CARD=$(printf '%s' "$FIXED" | extract "['card']['card']")
[ "$(printf '%s' "$FIXED" | extract "['card']['grid']")" = \
  '{"copper": {"north": 1, "south": 0}, "linen": {"north": 0, "south": 1}}' ] \
    || fail "fixed control ticket did not reduce to the positive diagonal"
BEFORE_REV=$(cli copy-b board bench | extract "['revision']")
cli copy-b install bench "$FIXED_CARD" >/dev/null
F1=$(cli copy-b route bench copper copper-swap | extract "['route']")
F2=$(cli copy-b route bench linen linen-swap | extract "['route']")
[ "$(printf '%s' "$F1" | extract "['expert']")" = "north" ] || fail "copper not routed to north"
[ "$(printf '%s' "$F2" | extract "['expert']")" = "south" ] || fail "linen not routed to south"
[ "$(printf '%s' "$F1" | extract "['cache_hit']")" = "False" ] || fail "swap seat should start cold"
# invalid installs are refused without consuming a revision
if cli copy-b install bench "$A_WARM_CARD" 2>"$WORK/stale.err"; then
    fail "stale-epoch card was installed"
fi
grep -q 'source epoch' "$WORK/stale.err" || fail "unexpected stale error"
AFTER_REV=$(cli copy-b board bench | extract "['revision']")
[ "$AFTER_REV" = "$((BEFORE_REV + 3))" ] || fail "failed install consumed a revision ($BEFORE_REV -> $AFTER_REV)"
cli copy-b export bench >"$WORK/export-fixed.json"
[ "$(extract "['queues']['copper']['experts']['north']" <"$WORK/export-fixed.json")" = "1" ] || fail "copper export"
[ "$(extract "['queues']['linen']['experts']['south']" <"$WORK/export-fixed.json")" = "1" ] || fail "linen export"

echo
echo '=== 5. HTTP desk exercises the same store and methods (copy-b) ==='
PORT=22391
( cd "$WORK/copy-b/run" && PYTHONDONTWRITEBYTECODE=1 "$PY" -I -c '
import sys
sys.path.insert(0, sys.argv[1])
sys.argv = ["seatweave", *sys.argv[2:]]
from seatweave.__main__ import main
raise SystemExit(main())
' "$WORK/copy-b/src" --db "http.sqlite" serve --port "$PORT" ) &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
for _ in $(seq 1 50); do
    if "$PY" -I -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:$PORT/healthz',timeout=1)" 2>/dev/null; then
        break
    fi
    sleep 0.2
done
HTTP_POST() { "$PY" -I - "$PORT" "$1" "$2" <<'PY'
import json,sys,urllib.request
port,route,payload = sys.argv[1],sys.argv[2],sys.argv[3]
req = urllib.request.Request(f'http://127.0.0.1:{port}{route}',
                             data=payload.encode(),headers={'Content-Type':'application/json'})
print(urllib.request.urlopen(req,timeout=5).read().decode())
PY
}
doc_wrap() { "$PY" -I -c 'import json,sys; print(json.dumps({"document": json.load(open(sys.argv[1]))}))' "$1"; }
HTTP_POST /boot "$(doc_wrap "$WORK/copy-b/samples/rack.json")" >/dev/null
HTTP_POST /capture "$(doc_wrap "$WORK/copy-b/samples/whole.json")" >/dev/null
HTTP_POST /publish '{"capture":"seam","rack":"bench","mode":"nearest"}' >"$WORK/http-publish.json"
HTTP_CARD=$(extract "['card']['card']" <"$WORK/http-publish.json")
[ "$HTTP_CARD" = "$A_NEAR_CARD" ] || fail "HTTP produced a different nearest card"
HTTP_POST /install "{\"rack\":\"bench\",\"card\":\"$HTTP_CARD\"}" >/dev/null
HTTP_R=$(HTTP_POST /route '{"rack":"bench","row":"copper","request":"http-1"}')
[ "$(printf '%s' "$HTTP_R" | extract "['route']['expert']")" = "north" ] || fail "HTTP route expert"
[ "$(printf '%s' "$HTTP_R" | extract "['route']['cache_hit']")" = "False" ] || fail "HTTP route should be cold"
"$PY" -I -c "import json,urllib.request; r=json.load(urllib.request.urlopen('http://127.0.0.1:$PORT/export/bench')); assert r['cold']==1 and r['queues']['copper']['experts']=={'north':1}, r; print('HTTP export ok')"
kill $SERVER && wait $SERVER 2>/dev/null || true
trap - EXIT

echo
echo '=== 6. ordinary demo, fuzz and the unittest suite still work ==='
run_isolated() {  # $1 copy, rest: module args
    local copy="$1"; shift
    ( cd "$WORK/$copy/run" && PYTHONDONTWRITEBYTECODE=1 "$PY" -I -c '
import sys,unittest
sys.path.insert(0, sys.argv[1])
sys.argv = ["seatweave", *sys.argv[2:]]
from seatweave.__main__ import main
raise SystemExit(main())
' "$WORK/$copy/src" "$@" )
}
run_isolated copy-a --db demo.sqlite demo >"$WORK/demo.json"
[ "$(extract "['export']['requests']" <"$WORK/demo.json")" = "2" ] || fail "demo regression"
run_isolated copy-a fuzz --seed 317 --cases 60 >"$WORK/fuzz.json"
[ "$(extract "['conflicts_rejected']" <"$WORK/fuzz.json")" = "60" ] || fail "fuzz regression"
( cd "$ROOT" && PYTHONPATH="$ROOT/src" PYTHONDONTWRITEBYTECODE=1 "$PY" -m unittest -q ) \
    2>"$WORK/unittest.err" || { cat "$WORK/unittest.err"; fail "unittest suite"; }

echo
echo "ALL VERIFICATION STEPS PASSED (workspace kept at $WORK)"
