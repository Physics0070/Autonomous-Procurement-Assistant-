"""Do the team's 24,000 synthetic HSN item descriptions help the shipped (BM25) HSN suggestion on real items?

Two ways to use them, both scored on the 85 held-out benchmark items and the team's 750 labelled items
(neither is used for any choice here; descriptions matching a scored item word-for-word are removed first):
  * "docs":     append each heading's synthetic descriptions to its official text before BM25 indexing;
  * "examples": answer with the heading of the closest synthetic description (the app's no-model fallback,
                which today uses the 750 labelled items), against BM25 alone.

The generator built part of its text from the 434 items of the 750 that its own split calls "train", so scores on the
750 are leaky; the clean comparison is on the items it never used (its "val" and "test" splits, pass the splits file).

Usage (from backend/):  python -m ml.experiments.synthetic_hsn <hsn_descriptions.csv> [<hsn_labelled_splits.csv>]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ml.experiments.hsn_hybrid import paired_ci
from ml.hsn import BENCHMARK_PATH, LABELLED_PATH, Bm25, Examples, HsnIndex, normalize_item

RESULTS = Path(__file__).resolve().parent / "results" / "synthetic_hsn.json"
CUTS = [1, 5, 30]


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _hits(rank, items, truths) -> np.ndarray:
    return np.array([[t in rank(i)[:c] for c in CUTS] for i, t in zip(items, truths)], dtype=float)


def main(argv: list[str] | None = None) -> int:
    args = argv or sys.argv[1:]
    synth = pd.read_csv(Path(args[0]), dtype={"hsn_heading": str})
    synth["hsn_heading"] = synth["hsn_heading"].str.zfill(4)
    bench = pd.read_csv(BENCHMARK_PATH, dtype=str)
    test = bench[bench["split"] == "test"]
    labelled = pd.read_csv(LABELLED_PATH, dtype={"heading": str})
    labelled["heading"] = labelled["heading"].str.zfill(4)

    scored = {_key(x) for x in list(test["item"]) + list(labelled["item"])}
    overlap = synth["description"].map(_key).isin(scored)
    synth = synth[~overlap]
    index = HsnIndex.load()
    known = synth["hsn_heading"].isin(index.headings)

    # BM25 over official text + synthetic descriptions of the same heading.
    extra = synth[known].groupby("hsn_heading")["description"].apply(lambda s: " ".join(s.str.lower()))
    docs_frame = pd.read_excel(Path(__file__).resolve().parents[1] / "data" / "india" / "HSN_SAC.xlsx",
                               sheet_name="HSN_MSTR", dtype=str).dropna()
    docs_frame["HSN_CD"] = docs_frame["HSN_CD"].str.strip()
    docs_frame = docs_frame[docs_frame["HSN_CD"].str.len() >= 4]
    text = docs_frame["HSN_Description"].str.replace("~", " ", regex=False).str.lower()
    docs = text.groupby(docs_frame["HSN_CD"].str[:4]).apply(lambda p: " ".join(dict.fromkeys(p)))
    augmented = Bm25([d + " " + normalize_item(extra.get(h, "")) for h, d in zip(docs.index, docs)])

    def shipped(item):
        return [s["heading"] for s in index.suggest(item, k=max(CUTS))]

    def with_docs(item):
        scores = augmented.scores(normalize_item(item))
        order = np.lexsort((-index.similarity(item), -scores))[:max(CUTS)]
        return [index.headings[i] for i in order]

    pool = Examples(synth["description"].tolist(), synth["hsn_heading"].tolist(), None, None)
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize
    pool.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    pool.matrix = normalize(pool.vectorizer.fit_transform([normalize_item(i) for i in pool.items]))

    def nearest_then_bm25(item):
        near = pool.nearest(item, 1)
        head = [near[0]["heading"]] if near and index.exists(near[0]["heading"]) else []
        return head + [h for h in shipped(item) if h not in head]

    report = {"synthetic_rows": int(len(synth) + overlap.sum()), "removed_exact_overlap": int(overlap.sum()),
              "synthetic_headings": int(synth["hsn_heading"].nunique()),
              "headings_covered_by_test_85": float(test["heading"].isin(synth["hsn_heading"]).mean()),
              "headings_covered_by_labelled_750": float(labelled["heading"].isin(synth["hsn_heading"]).mean()),
              "sets": {}}
    sets = [("test_85", test, "heading"), ("labelled_750 (leaky)", labelled, "heading")]
    if len(args) > 1:
        splits = pd.read_csv(args[1])
        unseen = set(splits.loc[splits["split"].isin(["val", "test"]), "id"])
        only_test = set(splits.loc[splits["split"] == "test", "id"])
        sets += [("labelled_unseen_by_generator_312", labelled[labelled["id"].isin(unseen)], "heading"),
                 ("labelled_generator_test_153", labelled[labelled["id"].isin(only_test)], "heading")]
    for name, frame, truth in sets:
        base = _hits(shipped, frame["item"], frame[truth])
        out = {"bm25_shipped": dict(zip([f"at{c}" for c in CUTS], base.mean(0).round(4).tolist()))}
        for label, rank in [("bm25_plus_synthetic_docs", with_docs), ("closest_synthetic_example_first", nearest_then_bm25)]:
            hits = _hits(rank, frame["item"], frame[truth])
            out[label] = {**dict(zip([f"at{c}" for c in CUTS], hits.mean(0).round(4).tolist())),
                          "top1_change_ci95": paired_ci(base[:, 0], hits[:, 0]),
                          "fixed": int(((hits[:, 0] == 1) & (base[:, 0] == 0)).sum()),
                          "broken": int(((hits[:, 0] == 0) & (base[:, 0] == 1)).sum())}
        report["sets"][name] = out
        print(name, json.dumps(out), flush=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    print({k: v for k, v in report.items() if k != "sets"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
