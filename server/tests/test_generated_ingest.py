from copy import deepcopy
import json
import os
from pathlib import Path
from zipfile import ZipFile

import pytest

from server.api.database import connect_database
from server.ingest_generated_problems import insert_drafts, read_verified_batch


@pytest.fixture
def batch(tmp_path):
    root = Path(__file__).resolve().parents[2]
    previews = json.loads(
        (root / "tests/independent_validation/representative_previews.json").read_bytes()
    )
    kinds = {"matrix_multiplication", "invertibility_determination", "transpose_algebra"}
    payloads = [payload for payload in previews if payload["problem_type"] in kinds]
    assert len(payloads) == len(kinds)
    validation = tmp_path / "validation"
    validation.mkdir()
    (tmp_path / "summary.json").write_text(
        json.dumps({"status": "passed_technical_checks_pending_policy_review"}), encoding="utf-8"
    )
    (tmp_path / "run_config.json").write_text(json.dumps({"policy": "extended"}), encoding="utf-8")
    rows = []
    with ZipFile(validation / "previews.zip", "w") as archive:
        archive.writestr("inventory.json", "{}")
        for index, payload in enumerate(payloads):
            name = f"start_{index}.json"
            archive.writestr(name, json.dumps(payload))
            rows.append({
                "file": name, "result": "passed", "type": payload["problem_type"],
                "actual_seed": payload["seed"], "unit": payload["template_snapshot"]["taxonomy"]["unit_id"],
            })
    (validation / "validation.json").write_text(
        json.dumps({"results": rows, "total_checked": len(rows), "counts": {"passed": len(rows)}}),
        encoding="utf-8",
    )
    return tmp_path, payloads


def test_tampered_preview_is_rejected(batch):
    run_dir, payloads = batch
    with ZipFile(run_dir / "validation/previews.zip", "w") as archive:
        archive.writestr("inventory.json", "{}")
        for index, payload in enumerate(deepcopy(payloads)):
            if index == 0:
                payload["statement"] += " 변조"
            archive.writestr(f"start_{index}.json", json.dumps(payload))
    with pytest.raises(ValueError, match="Independent validation failed"):
        read_verified_batch(run_dir)


def test_same_batch_inserts_zero_on_second_run(batch):
    dsn = os.environ.get("PROBLEM_BANK_INGEST_TEST_DSN")
    if not dsn:
        pytest.skip("Set PROBLEM_BANK_INGEST_TEST_DSN to a migrated test database")
    run_dir, _ = batch
    records = read_verified_batch(run_dir)

    with connect_database(dsn) as connection:
        with connection.transaction(force_rollback=True):
            # A hand-authored copy is a duplicate even with harmless whitespace changes.
            problem_id, = connection.execute(
                "INSERT INTO problem_bank.problems (subject, chapter) VALUES (%s, %s) RETURNING id",
                ("linear_algebra", "manual"),
            ).fetchone()
            connection.execute(
                """INSERT INTO problem_bank.problem_revisions
                    (problem_id, version, statement, answer_format)
                    VALUES (%s, 1, %s, 'integer')""",
                (problem_id, "\t" + records[0]["statement"].replace(" ", "  ") + "\n"),
            )
            assert insert_drafts(connection, records) == 2
            assert insert_drafts(connection, records) == 0
            rows = connection.execute(
                """SELECT r.generation_metadata->>'problem_type', r.status, r.answer_format, k.value
                   FROM problem_bank.problem_revisions AS r
                   JOIN problem_bank.answer_keys AS k ON k.revision_id = r.id
                   WHERE r.source = 'generated'"""
            ).fetchall()
            assert {kind: (status, fmt, value) for kind, status, fmt, value in rows} == {
                payload["problem_type"]: ("draft", "exact_json", payload["expected_answer"])
                for payload in records[1:]
            }
