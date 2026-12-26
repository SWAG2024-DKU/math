"""Generate and verify seven new problems per linear-algebra problem type."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import sys


def generate_type(template_path, start_seed, count, existing):
    from app.schemas.problem_template import ProblemTemplate
    from scripts.problems.common.independent_instance_validator import validate_payload
    from scripts.problems.common.problem_instance_generator import (
        ProblemGenerationError,
        generate_problem_instance,
    )
    from server.ingest_generated_problems import normalized_statement

    template = ProblemTemplate.model_validate_json(template_path.read_bytes())
    kind = template.classification.problem_type
    seed = start_seed
    used = set(existing)
    accepted = []
    for _ in range(160):
        try:
            result = generate_problem_instance(template, seed=seed)
        except ProblemGenerationError:
            seed += 1
            continue
        seed = max(seed, result.seed) + 1
        payload = result.instance
        statement = normalized_statement(payload["statement"])
        if statement in used or validate_payload(payload)["result"] != "passed":
            continue
        used.add(statement)
        accepted.append(payload)
        if len(accepted) == count:
            return accepted, seed
    raise RuntimeError(f"{kind}: only {len(accepted)} of {count} new problems found")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--review-run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Include the original 186 problems in the output")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("The output file already exists.")
    if args.workers < 1:
        parser.error("--workers must be at least 1.")
    project = args.project_root.resolve()
    sys.path.insert(0, str(project))

    from dotenv import dotenv_values
    import psycopg
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    from server.ingest_generated_problems import normalized_statement
    from scripts.problems.linear_algebra.review_linear_algebra_diversity import _resolve

    review_run = _resolve(args.review_run)
    root = review_run / "candidates/a/templates"
    manifest = json.loads((root / "manifest_linear_algebra.json").read_bytes())
    summary = json.loads((review_run / "summary.json").read_bytes())
    if summary["status"] not in {
        "passed_automatic_checks_only", "passed_technical_checks_pending_policy_review"
    }:
        parser.error("The source templates must come from a passing review run.")

    templates = {}
    for name in manifest["generated_files"]:
        path = root / name
        template = json.loads(path.read_bytes())
        kind = template["classification"]["problem_type"]
        if kind in templates:
            parser.error(f"Repeated template type: {kind}")
        templates[kind] = path
    if len(templates) != 62:
        parser.error(f"Expected 62 template types, got {len(templates)}.")

    dsn = (dotenv_values(project / "server/.env", interpolate=False)
           .get("SUPABASE_DATABASE_URL") or "").strip()
    try:
        info = conninfo_to_dict(dsn)
        if not info.get("host", "").endswith(".pooler.supabase.com") or info.get("port") != "5432":
            parser.error("Set SUPABASE_DATABASE_URL to the Supabase Session pooler URI.")
        if info.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            dsn = make_conninfo(dsn, sslmode="require")
        with psycopg.connect(dsn, connect_timeout=10) as db:
            db.execute("SET TRANSACTION READ ONLY")
            rows = db.execute("""
                SELECT r.statement, r.source, r.generation_metadata
                FROM problem_bank.problem_revisions AS r
                JOIN problem_bank.problems AS p ON p.id = r.problem_id
                WHERE p.subject = 'linear_algebra'
            """).fetchall()
    except psycopg.Error as exc:
        raise SystemExit(f"Supabase read-only check failed ({type(exc).__name__}).") from None

    existing = {normalized_statement(statement) for statement, _, _ in rows}
    counts = Counter()
    next_seeds = {}
    stored_keys = set()
    for statement, source, metadata in rows:
        if source == "generated":
            kind = metadata["problem_type"]
            counts[kind] += 1
            next_seeds[kind] = max(next_seeds.get(kind, 0), int(metadata["seed"]) + 1)
            stored_keys.add((kind, int(metadata["seed"]), normalized_statement(statement)))
    if counts != Counter({kind: 3 for kind in templates}):
        parser.error("Supabase must contain exactly 3 generated problems per target type.")

    baseline = []
    if args.baseline:
        baseline = json.loads(args.baseline.read_bytes())["problems"]
        baseline_keys = {
            (payload["problem_type"], payload["seed"], normalized_statement(payload["statement"]))
            for payload in baseline
        }
        if len(baseline) != 186 or len(baseline_keys) != 186 or baseline_keys != stored_keys:
            parser.error("The baseline does not match the 186 generated problems in Supabase.")

    staged = {}
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs = {
            executor.submit(generate_type, path, next_seeds[kind], 7, existing): kind
            for kind, path in templates.items()
        }
        for job in as_completed(jobs):
            kind = jobs[job]
            staged[kind] = job.result()
            print(f"{len(staged)}/62: {kind} verified", flush=True)

    batch = []
    for kind in sorted(templates):
        candidates, seed = staged[kind]
        accepted = []
        for payload in candidates:
            statement = normalized_statement(payload["statement"])
            if statement not in existing:
                existing.add(statement)
                accepted.append(payload)
        if len(accepted) < 7:
            extra, _ = generate_type(templates[kind], seed, 7 - len(accepted), existing)
            existing.update(normalized_statement(p["statement"]) for p in extra)
            accepted.extend(extra)
        batch.extend(accepted)

    totals = Counter(payload["problem_type"] for payload in batch)
    if totals != Counter({kind: 7 for kind in templates}):
        raise RuntimeError("The generated batch does not meet the per-type quota.")
    if baseline:
        batch = sorted(baseline + batch, key=lambda payload: (payload["problem_type"], payload["seed"]))
        totals = Counter(payload["problem_type"] for payload in batch)
        if totals != Counter({kind: 10 for kind in templates}):
            raise RuntimeError("The combined batch does not meet the per-type quota.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump({"verified": len(batch), "per_type": totals, "problems": batch},
                  stream, ensure_ascii=False, indent=2)
    print(f"Verified and saved {len(batch)} new problems to {args.output}")


if __name__ == "__main__":
    main()
