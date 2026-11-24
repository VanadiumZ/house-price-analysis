"""Validate two blinded coder files and assemble private CSVs for E6 evaluation."""

import argparse
import csv
from pathlib import Path

import pandas as pd

from airbnbstudy.artifacts import write_csv, write_json
from airbnbstudy.ingest import file_sha256
from airbnbstudy.nlp import PATTERNS


def read_assignments(path: Path, expected: set[int]) -> dict[int, set[str]]:
    labels = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row, codes = line.split("\t", maxsplit=1)
        row = int(row)
        if row in labels:
            raise ValueError(f"Repeated review row {row} in {path.name}")
        names = set(codes.split(",")) if codes else set()
        if not names <= PATTERNS.keys():
            raise ValueError(f"Unknown topic names in {path.name}, row {row}: {names - PATTERNS.keys()}")
        labels[row] = names
    if set(labels) != expected:
        raise ValueError(f"{path.name} review rows differ: missing {expected - labels.keys()}, "
                         f"unexpected {labels.keys() - expected}")
    return labels


def binary_frame(keys, labels):
    result = [{"review_key": keys[row], **{topic: int(topic in labels[row]) for topic in PATTERNS}}
              for row in sorted(labels)]
    return pd.DataFrame(result)


def assemble(directory: Path, adjudicate: bool):
    work = directory / "agent_annotation"
    blind = pd.read_csv(directory / "annotation_blinded_private.csv", keep_default_na=False)
    blind.index = range(1, len(blind) + 1)
    keys = blind.review_key.to_dict()
    overlap_keys = set(pd.read_csv(directory / "annotation_double_code_private.csv").review_key)
    overlap = set(blind.index[blind.review_key.isin(overlap_keys)])
    expected = {coder: set(pd.read_csv(work / f"input_{coder}.csv", usecols=["row"]).row)
                for coder in ("a", "b")}
    if (expected["a"] | expected["b"] != set(keys) or expected["a"] & expected["b"] != overlap
            or len(overlap) != len(overlap_keys) or not blind.review_key.is_unique):
        raise ValueError("Coder assignment differs from the blinded review design")
    files = [work / f"labels_{coder}.tsv" for coder in ("a", "b")]
    a, b = (read_assignments(path, expected[coder]) for path, coder in zip(files, ("a", "b"), strict=True))
    disputes = {row for row in overlap if a[row] != b[row]}
    write_csv(work / "disputes_private.csv", pd.DataFrame([
        {"row": row, "a_only": ",".join(sorted(a[row] - b[row])),
         "b_only": ",".join(sorted(b[row] - a[row])), "text": blind.at[row, "text"]}
        for row in sorted(disputes)
    ], columns=["row", "a_only", "b_only", "text"]))
    if not adjudicate:
        return {"double_coded_rows": len(overlap), "rows_with_disputes": len(disputes)}

    verdict_path = work / "verdicts.tsv"
    verdicts = {}
    with verdict_path.open(encoding="utf-8", newline="") as source:
        for number, codes, reason in csv.reader(source, delimiter="\t"):
            row = int(number)
            if row not in disputes or row in verdicts or not reason.strip():
                raise ValueError(f"Invalid adjudication or missing rationale for row {row}")
            topics = set(codes.split(",")) if codes else set()
            if not (a[row] & b[row]) <= topics <= (a[row] | b[row]):
                raise ValueError(f"Adjudication changes an agreed label at row {row}")
            verdicts[row] = topics
    if set(verdicts) != disputes:
        raise ValueError(f"Missing verdicts: {disputes - verdicts.keys()}")
    reconciled = {**a, **b, **verdicts}
    for writer, annotations in (
        ("coder_a.csv", {row: a[row] for row in overlap}),
        ("coder_b.csv", {row: b[row] for row in overlap}),
        ("reconciled.csv", reconciled),
    ):
        write_csv(work / writer, binary_frame(keys, annotations))
    summary = {
        "annotation_source": "ai_assisted", "review_rows": len(reconciled), "double_coded_rows": len(overlap),
        "rows_with_disputes": len(disputes), "binary_label_disputes": sum(len(a[row] ^ b[row]) for row in overlap),
        "coder_assigned_rows": {key: len(rows) for key, rows in expected.items()},
        "original_coder_sha256": {path.name: file_sha256(path) for path in files},
        "adjudication_sha256": file_sha256(verdict_path),
    }
    write_json(work / "assembly_manifest.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--adjudicate", action="store_true")
    args = parser.parse_args()
    print(assemble(args.directory, args.adjudicate))
