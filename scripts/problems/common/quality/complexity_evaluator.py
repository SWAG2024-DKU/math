"""행렬 원소 수와 답 표현 길이는 연산 부담을 짐작하기 위한 보조 지표다."""
import json
import re


def measure(p):
    matrices = [v for v in p["parameters"].values()
                if isinstance(v, list) and v and isinstance(v[0], list)]
    answer = json.dumps(p["expected_answer"], ensure_ascii=False)
    return {"input_cells": sum(len(row) for a in matrices for row in a),
            "max_rows": max((len(a) for a in matrices), default=0),
            "answer_chars": len(answer),
            "fractions": len(re.findall(r"\d+/\d+", answer)),
            "radicals": answer.count("sqrt")}
