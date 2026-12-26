"""실제 검토본의 교체 이력을 확인한다. 고정 행 번호에 의존하지 않는다."""
from scripts.problems.linear_algebra.explanation_input import match_evidence


def check_part1(fixtures: dict) -> None:
    """fixtures에는 load_batch의 결과를 전달한다."""
    for h, change in fixtures["replacements"].items():
        row = change["source_row"]
        item = fixtures["problems"][row - 1]
        evidence = match_evidence(item, fixtures)
        if (change["old_hash"] not in fixtures["blocked"] or
                evidence["origin"] != "replacement" or evidence["payload_hash"] != h):
            raise AssertionError(f"교체 이력이 맞지 않는 문항 {row}")
