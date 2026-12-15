#!/usr/bin/env python3
"""Rebuild the phone app's bundled prompt list (app/src/main/assets/sentences.csv).

The desktop recorder's list changed: ids 00001-04999 now hold the 4 999 diverse
sentences, but recordings already made on a phone were saved under those ids
against the *old* texts. Re-using the ids would pair old takes with new text in
metadata.csv, so:

  * the new diverse sentences get their own ids, d00001-d04999, and are shown
    first (in the desktop recorder's coverage order);
  * every id the phone app already knew keeps its text, so existing takes
    still export correctly and still count as recorded - the old 00001-04999
    sentences that are not repeated in the new list follow at the end;
  * a new sentence whose text already exists in the old list reuses that id.

`order_for_coverage` / `bundled` below are a port of
crates/voice-me-recorder/src/sentences.rs; run `--check-port` to verify the
port by regenerating the old phone list from the old desktop list.

  python3 android-recorder/tools/rebuild_sentences.py            # rewrite the asset
  python3 android-recorder/tools/rebuild_sentences.py --check-port
"""
import heapq, os, re, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSET = os.path.join(ROOT, "android-recorder/app/src/main/assets/sentences.csv")
LONG = os.path.join(ROOT, "crates/voice-me-recorder/assets/sentences-tr-20000.csv")
SHORT = os.path.join(ROOT, "crates/voice-me-recorder/assets/sentences-tr-short.csv")
LONG_PER_SHORT = 3


def clean_text(t):
    t = t.replace("i̇", "i").replace("İ", "İ").replace("|", ",")
    return " ".join(t.split())


def parse(csv):
    seen, out = set(), []
    for line in csv.lstrip("﻿").split("\n"):
        if "|" not in line:
            continue
        i, t = line.split("|", 1)
        i, t = i.strip(), clean_text(t)
        if i and all(c.isalnum() or c in "_-" for c in i) and t and i not in seen:
            seen.add(i)
            out.append((i, t))
    return out


def rust_lower(word):  # word.replace('I','ı').replace('İ','i').to_lowercase()
    return word.replace("I", "ı").replace("İ", "i").lower()


def order_for_coverage(sentences):
    feats = []
    for _, text in sentences:
        seen, out = set(), []
        for word in re.split(r"[\W\d_]+", text):  # runs of non-letters separate words
            if not word:
                continue
            word = rust_lower(word)
            padded = "^" + word + "$"
            keys = [("w:" + word, 3)] + [("b:" + padded[k:k + 2], 1) for k in range(len(padded) - 1)]
            for key, w in keys:
                if key not in seen:
                    seen.add(key)
                    out.append((key, w))
        feats.append(out)
    lengths = [max(len(t), 1) for _, t in sentences]
    covered = set()

    def score(i):
        return sum(w for k, w in feats[i] if k not in covered) * 1_000_000 // lengths[i]

    # max-heap on (score, Reverse(index)): larger score first, smaller index first on ties
    heap = [(-score(i), i) for i in range(len(sentences))]
    heapq.heapify(heap)
    order = []
    while heap:
        neg, i = heapq.heappop(heap)
        fresh = score(i)
        if fresh < -neg:
            heapq.heappush(heap, (-fresh, i))
            continue
        covered.update(k for k, _ in feats[i])
        order.append(i)
    return [sentences[i] for i in order]


def bundled(long_csv, short_csv):
    long_ = iter(order_for_coverage(parse(long_csv)))
    short = iter(order_for_coverage(parse(short_csv)))
    out = []
    while True:
        before = len(out)
        for _ in range(LONG_PER_SHORT):
            s = next(long_, None)
            if s:
                out.append(s)
        s = next(short, None)
        if s:
            out.append(s)
        if len(out) == before:
            break
    out.extend(short)
    return out


def git_show(rev, path):
    return subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], check=True,
                          capture_output=True).stdout.decode("utf-8")


def check_port():
    rev = "f9aedf4^"  # the desktop list the phone's current asset was dumped from
    old_long = git_show(rev, "crates/voice-me-recorder/assets/sentences-tr-20000.csv")
    old_short = git_show(rev, "crates/voice-me-recorder/assets/sentences-tr-short.csv")
    mine = bundled(old_long, old_short)
    theirs = parse(git_show("HEAD", "android-recorder/app/src/main/assets/sentences.csv"))
    same = mine == theirs
    print(f"port reproduces the phone's old list: {same} ({len(mine)} vs {len(theirs)})")
    if not same:
        for k, (a, b) in enumerate(zip(mine, theirs)):
            if a != b:
                print("first difference at", k, a, b)
                break
    sys.exit(0 if same else 1)


def main():
    legacy = parse(open(ASSET, encoding="utf-8-sig").read())
    legacy_ids = {i for i, _ in legacy}
    # Entries of an earlier run of this script are not legacy: only ids the
    # phone app shipped before the diverse set count.
    legacy = [(i, t) for i, t in legacy if not re.fullmatch(r"d\d{5}", i)]
    legacy_ids = {i for i, _ in legacy}
    text_to_id = {}
    for i, t in legacy:
        text_to_id.setdefault(t, i)
    new = bundled(open(LONG, encoding="utf-8-sig").read(), open(SHORT, encoding="utf-8-sig").read())
    out, used = [], set()
    for i, t in new:
        if re.fullmatch(r"0\d{4}", i) and i <= "04999":  # the diverse set
            i = text_to_id.get(t) or "d" + i
        if i in used:
            continue
        # an id the phone already knew keeps the text it had
        out.append((i, dict(legacy).get(i, t)))
        used.add(i)
    out.extend((i, t) for i, t in legacy if i not in used)
    with open(ASSET, "w", encoding="utf-8") as f:
        f.write("".join(f"{i}|{t}\n" for i, t in out))
    print(f"{len(out)} sentences: {sum(1 for i, _ in out if re.fullmatch(r'd\d{5}', i))} new d-ids first, "
          f"{len(legacy)} legacy ids kept")


if __name__ == "__main__":
    check_port() if "--check-port" in sys.argv else main()
