"""Generate a reviewed Preview batch or import an existing one as drafts."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from psycopg.types.json import Jsonb

from scripts.problems.common.independent_instance_validator import validate_payload

from .api.database import connect_database


PASSED_STATUSES = {
    "passed_automatic_checks_only",
    "passed_technical_checks_pending_policy_review",
}
SUBJECT = "linear_algebra"
REVIEW_MODULE = "scripts.problems.linear_algebra.review_linear_algebra_diversity"


def normalized_statement(statement):
    # Use the same whitespace normalization for the existing rows in SQL.
    return re.sub(r"[ \t\r\n]+", " ", statement).strip(" ")


def read_verified_batch(run_dir):
    validation_dir = run_dir / "validation"
    summary = json.loads((run_dir / "summary.json").read_bytes())
    config = json.loads((run_dir / "run_config.json").read_bytes())
    if summary.get("status") not in PASSED_STATUSES or config.get("policy") != "extended":
        raise ValueError("An extended batch must pass the diversity review before import")

    report = json.loads((validation_dir / "validation.json").read_bytes())
    results = report["results"]
    if (not results or any(row.get("result") != "passed" for row in results)
            or report["counts"] != {"passed": len(results)}
            or report["total_checked"] != len(results)):
        raise ValueError("The batch must have a passing independent verdict for every item")

    by_path = {row["file"]: row for row in results}
    if len(by_path) != len(results):
        raise ValueError("Duplicate paths in the independent validation report")

    records = []
    with ZipFile(validation_dir / "previews.zip") as archive:
        names = archive.namelist()
        if (len(set(names)) != len(names)
                or set(names) != set(by_path) | {"inventory.json"}
                or "inventory.json" in by_path):
            raise ValueError("The Preview archive does not match the validation report")

        for name, row in by_path.items():
            payload = json.loads(archive.read(name))
            if (payload["subject_id"] != SUBJECT or payload["publishable"] is not False
                    or payload["problem_type"] != row["type"]
                    or payload["seed"] != row["actual_seed"]
                    or payload["template_snapshot"]["taxonomy"]["unit_id"] != row["unit"]):
                raise ValueError(f"Preview identity mismatch: {name}")
            # The report records what passed earlier. Verify the bytes being imported.
            verdict = validate_payload(payload)
            if verdict["result"] != "passed":
                raise ValueError(f"Independent validation failed: {name}")
            records.append(payload)
    return records


def insert_drafts(connection, records):
    """Insert a verified batch in one transaction. Return the number inserted."""
    by_key = {}
    for payload in records:
        statement = normalized_statement(payload["statement"])
        key = hashlib.sha256(f"{SUBJECT}\n{statement}".encode("utf-8")).hexdigest()
        by_key.setdefault(key, (statement, payload))

    inserted = 0
    with connection.transaction():
        # A consistent order avoids lock cycles between overlapping batches.
        for key, (statement, payload) in sorted(by_key.items()):
            unit = payload["template_snapshot"]["taxonomy"]["unit_id"]
            parent = connection.execute(
                r"""
                INSERT INTO problem_bank.problems (subject, chapter, generated_key)
                SELECT %s, %s, %s
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM problem_bank.problems AS p
                    JOIN problem_bank.problem_revisions AS r ON r.problem_id = p.id
                    WHERE p.subject = %s
                      AND btrim(regexp_replace(r.statement, E'[ \t\r\n]+', ' ', 'g')) = %s
                )
                ON CONFLICT (generated_key) DO NOTHING
                RETURNING id
                """,
                (SUBJECT, unit, key, SUBJECT, statement),
            ).fetchone()
            if parent is None:
                continue

            metadata = {name: payload[name] for name in (
                "template_id", "template_version", "generation_rule_id",
                "generation_rule_version", "problem_type", "answer_type", "seed",
            )}
            revision_id, = connection.execute(
                """
                INSERT INTO problem_bank.problem_revisions
                    (problem_id, version, statement, answer_format, source, status, generation_metadata)
                VALUES (%s, 1, %s, 'exact_json', 'generated', 'draft', %s)
                RETURNING id
                """,
                (parent[0], payload["statement"], Jsonb(metadata)),
            ).fetchone()
            connection.execute(
                "INSERT INTO problem_bank.answer_keys (revision_id, value) VALUES (%s, %s)",
                (revision_id, Jsonb(payload["expected_answer"])),
            )
            inserted += 1
    return inserted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--generate", action="store_true", help="Generate and review a new batch")
    parser.add_argument("--seed-start", type=int, default=17)
    parser.add_argument("--count", type=int, default=3, help="New problems requested per type")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--insert", action="store_true", help="Write verified drafts using DATABASE_URL")
    args = parser.parse_args(argv)

    run_dir = args.run_dir.resolve()
    if args.generate:
        root = Path(__file__).resolve().parents[1]
        subprocess.run(
            [sys.executable, "-m", REVIEW_MODULE, "--execute", "--technical-review",
             "--policy", "extended", "--output-dir", str(run_dir),
             "--seed-start", str(args.seed_start), "--count", str(args.count),
             "--timeout", str(args.timeout)],
            cwd=root,
            check=True,
        )

    records = read_verified_batch(run_dir)
    report = {"verified": len(records)}
    if args.insert:
        with connect_database() as connection:
            added = insert_drafts(connection, records)
        report.update(inserted=added, duplicates=len(records) - added)
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
