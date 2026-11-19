#!/usr/bin/env python3
"""Verify a hash-chained audit log.

  verify_chain.py audit.jsonl                      # internal consistency
  verify_chain.py audit.jsonl --expect-head <hash> # also match a signed, off-box anchor

Internal consistency catches an edited or deleted line. Only the anchor catches a
log that was rewritten from scratch, which is why the head goes into the signed pack.
"""
import argparse
import hashlib
import json
import sys

GENESIS = "0" * 64


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--expect-head")
    a = ap.parse_args()

    prev, n, ok = GENESIS, 0, True
    with open(a.log, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            rec = json.loads(line)
            claimed = rec.pop("hash")
            if rec.get("prev_hash") != prev:
                print(f"BROKEN  line {n}: prev_hash does not match line {n-1} (a line was removed or reordered)")
                ok = False
            actual = hashlib.sha256((rec.get("prev_hash", "") + canonical(rec)).encode()).hexdigest()
            if actual != claimed:
                print(f"BROKEN  line {n}: content changed after it was written "
                      f"(event={rec.get('event')} tool={rec.get('tool')} decision={rec.get('decision')})")
                ok = False
            prev = claimed
    if ok:
        print(f"OK      {n} records, chain intact")
    print(f"HEAD    {prev}")
    if a.expect_head:
        if prev == a.expect_head:
            print("ANCHOR  head matches the signed evidence pack")
        else:
            print(f"ANCHOR  MISMATCH: signed pack expects {a.expect_head[:16]}…, log ends at {prev[:16]}…")
            ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
