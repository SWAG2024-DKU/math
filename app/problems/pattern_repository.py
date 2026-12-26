"""검증한 패턴을 선택적으로 DB에 저장한다. 기존 레코드를 덮어쓰지 않는다."""
from app.kb.concept_retriever import load_concepts
from app.problems.pattern_registry import registry
from scripts.problems.common.catalog_audit import ROOT


def insert_patterns(connection, patterns):
    from psycopg.types.json import Jsonb
    from psycopg.rows import dict_row
    from scripts.problems.common.catalog_audit import digest
    from app.schemas.problem_template import ProblemTemplate
    inserted = 0
    # 한 패턴이라도 버전 충돌이 발생하면 전체 작업을 되돌린다.
    with connection.transaction(), connection.cursor(row_factory=dict_row) as cur:
        for template, p, _ in patterns.values():
            cur.execute("SELECT payload FROM problem.problem_templates "
                        "WHERE template_id=%s AND template_version=%s FOR SHARE",
                        (p.template_id, p.template_version))
            row = cur.fetchone()
            if not row or ProblemTemplate.model_validate(row["payload"]) != template:
                raise ValueError(f"DB 템플릿이 없거나 다릅니다. {p.template_id}")
            data = p.model_dump(mode="json")
            cur.execute("INSERT INTO problem.problem_patterns "
                        "(pattern_id,pattern_version,template_id,template_version,payload) "
                        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (p.pattern_id, p.version, p.template_id, p.template_version, Jsonb(data)))
            inserted += cur.rowcount
            cur.execute("SELECT payload FROM problem.problem_patterns "
                        "WHERE pattern_id=%s AND pattern_version=%s",
                        (p.pattern_id, p.version))
            if digest(cur.fetchone()["payload"]) != digest(data):
                raise ValueError(f"같은 버전의 패턴 내용이 다릅니다. {p.pattern_id}")
    return inserted


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--insert", action="store_true", help="명시한 경우에만 DB에 저장")
    args = parser.parse_args()
    patterns = registry(ROOT, load_concepts(ROOT))
    if args.insert:
        from app.db.connection import get_connection
        with get_connection() as db:
            print("신규 등록", insert_patterns(db, patterns))
    else:
        print("DB 연결 없이 점검한 패턴 수", len(patterns))
