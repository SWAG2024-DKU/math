# STEP 0 → STEP 1 → STEP 2 Part 1 테스트 가이드

프로젝트 루트에 tests 폴더를 병합한다. 전체판은 STEP 1 프로젝트에 적용할 수 있으며 tests 전용판은 STEP 2 Part 1 구현이 필요하다. 기존 tests 폴더와 reports/part1_runs는 그대로 유지한다.

이전 part1.zip에서 루트에 생긴 실행기 두 개와 테스트 안내서만 정리하려면 새 테스트가 통과한 뒤 아래 명령을 실행한다. 원본과 일치하고 새 위치의 파일도 확인된 항목만 삭제한다. 개인 수정본은 남긴다.

```bat
python tests/cleanup_part1_root.py --apply
```

## 1. 준비

Windows Anaconda Prompt 또는 Conda가 설정된 CMD에서 실행한다. 아래 환경명은 기존 사용자 화면을 기준으로 했다. 실제 환경은 conda env list로 확인한다. environment.yml의 name이 math-kb-step0이면 그 이름으로 활성화한다.

```bat
cd /d E:\CODESTORE\data_scienceProjects\math_problem_platform
conda env list
conda activate math_problem_platform
python -c "import sys, jinja2, sympy, numpy, pydantic; print(sys.executable); print('IMPORT OK')"
```

활성화한 환경의 python.exe 경로와 IMPORT OK가 나오면 된다. 설치한 환경에서 바로 시작한다. 환경 파일을 pip install -r로 실행하지 않는다. 이 검사는 오프라인으로 진행하며 DB, 서버, LLM API가 필요하지 않다.

다음 자료를 기존 프로젝트에 유지한다.

- data/problem_previews/linear_algebra/linear-algebra-620.json 및 기존 data 전체
- reports/part1_runs/ 아래의 기존 후보 이력. STEP 0이 당시 템플릿과 원본을 대조할 때 사용한다.
- examples/step1_sources.jsonl 및 STEP 0~1의 코드와 테스트

## 2. 권장 방법 — 한 번에 실행

```bat
python tests/run_part1_tests.py
```

Windows CMD에서는 같은 환경에서 `tests\run_part1_tests.cmd`를 실행해도 된다. 둘 중 한 번만 실행한다. 실행기는 STEP 0 테스트에서 임시 카탈로그를 만들고 STEP 1 테스트 후 검토본을 확인한다. 수동 방법의 별도 audit 보고서는 생성하지 않는다.

- reports/step1/generate가 없거나 비어 있으면 유형당 20문항을 임시 폴더에 생성한다. 생성과 확인이 끝날 때까지 기다린다. 정상 보고서만 generate로 옮긴다.
- 기존 폴더에 자료가 있으면 그대로 읽는다. 기존 문항의 해시와 순서, 보고서 수량 및 교체 이력을 대조한다. 손상된 자료는 자동으로 덮어쓰지 않는다.
- 실패, 테스트 누락, 건너뜀은 종료 코드 1로 처리한다. 성공은 0이다. Windows CMD에서 바로 다음 줄에 `echo %ERRORLEVEL%`로 확인한다.

### 정상 출력 예시

기본 프로젝트 기준이다. 상세 테스트 이름과 실행 시간, 생성 진행 내역은 생략했다.

```text
Ran 8 tests in ...s
OK
Ran 15 tests in ...s
OK
STEP 1: REVIEW | existing=620 | generated=1240 | candidates=620 | replacements=1 | publishable=false
Ran 13 tests in ...s
OK
PASS | 36 tests | 0 skipped | 620 candidates | 62 types
```

REVIEW는 사람의 검토가 남아 있다는 뜻이다. 620개 기존 검사와 1,240개 생성 후보를 합치지 않는다. 이 기준본은 기존 619문항과 교체 1문항이 검토 대상이다. 실제 공개 승인은 수행하지 않는다.

## 3. 단계별 수동 점검

자동 실행 성공 후에는 생략 가능하다. 보고서 생성 명령은 같은 경로의 이전 결과를 교체하므로 필요하면 먼저 폴더를 백업한다. 앞 단계가 실패하면 원인을 해결한 다음 진행한다.

### 3.1 STEP 0 기본 검사

```bat
python -m unittest discover -s tests -p "test_step0.py" -v
```

8개 검사 후 OK. 별도 보고서를 남기려면 다음을 실행한다.

```bat
python -m scripts.problems.common.catalog_audit
```

기준본은 REVIEW와 reports/step0/summary.json 경로를 출력한다. 다음 경고 두 개는 기존 규칙 또는 템플릿의 버전이 같아도 내용 차이가 있음을 뜻한다.

```text
- candidate rule content differs from current rule under same ID and version
- same template version has different snapshot contents
```

errors가 비어 있는지 확인한다. --strict 모드는 해당 경고만 있어도 종료 코드 2를 반환한다.

### 3.2 STEP 1 테스트와 기존 문제 점검

```bat
python -m unittest discover -s tests -p "test_step1.py" -v
python -m scripts.problems.linear_algebra.step1
```

15개 검사 후 OK. 두 번째 명령은 REVIEW와 reports/step1/audit/summary.json 경로를 출력한다. audit만 실행하면 Part 1에서 사용하는 generate 보고서는 만들어지지 않는다.

### 3.3 STEP 1 검토본 생성

기존 정상 검토본이 있으면 생성 명령을 생략한다. 재생성하면 기존 reports/step1/generate의 결과가 교체된다.

```bat
python -m scripts.problems.linear_algebra.step1 --count 20
```

각 유형의 20 / 20 진행 표시 후 REVIEW와 reports/step1/generate/summary.json 경로가 출력된다. 종료 후 아래 명령으로 수치를 확인한다.

```bat
python -c "import json; s=json.load(open('reports/step1/generate/summary.json',encoding='utf-8')); print({k:s[k] for k in ('status','errors','existing','independent_passed','new_count','diversity_passed_types','blocked_existing','proposed_replacements','candidate_batch','publishable')})"
```

|필드|기준값|
|---|---|
|status|REVIEW|
|errors|0|
|existing / independent_passed|620 / 620|
|new_count / diversity_passed_types|1240 / 62|
|blocked_existing / proposed_replacements|1 / 1|
|candidate_batch / publishable|True / False|

### 3.4 STEP 2 Part 1

```bat
python -m unittest discover -s tests -p "test_step2_part1.py" -v
```

정상 결과는 13개 실행 후 OK다. OK (skipped=5)는 단위 테스트 8개만 통과한 경우다. 실제 연동을 확인하려면 3.3을 완료하고 다시 실행한다.

### 3.5 선택 사항 — 36개 함께 재검사

```bat
python -m unittest discover -s tests -p "test_step[012]*.py" -v
```

기준본은 36개 실행 후 OK이며 skipped가 없어야 한다. 이 패턴은 이후 추가한 STEP 2 테스트도 수집할 수 있다. 이 명령만으로는 검토본이 새로 만들어지지 않는다.

## 4. 오류별 확인 사항

|메시지|조치|
|---|---|
|ModuleNotFoundError|활성 환경과 python.exe 경로를 확인한다. 프로젝트 루트에서 실행한다.|
|unknown snapshot / Missing reports/part1_runs|기존 PJ 프로젝트의 reports/part1_runs 후보 이력을 복원한다. reports 전체를 삭제하지 않는다.|
|step1_sources.jsonl 누락|STEP 1 패키지의 examples 폴더를 확인한다.|
|INCOMPLETE / BAD_RUN|다른 생성 작업이 진행 중이면 완료를 기다린다. 중단된 결과라면 generate 폴더를 별도 보관한 뒤 다시 실행한다.|
|BAD_COUNT / Source changed / 해시 오류|다른 실행의 파일이 섞였는지 확인하고 기존 결과를 백업한 뒤 같은 원본으로 3.3을 다시 실행한다.|
|Ran 0 tests|현재 폴더 바로 아래에 tests 폴더가 있는지, ZIP 이름의 상위 폴더가 생겼는지 확인한다.|

이 테스트 범위는 Part 1 공통 구조와 데이터 연결까지다. Part 2~7 해설 생성, DB 등록, 승인, 사용자 채점은 검증 대상에 포함하지 않는다.
