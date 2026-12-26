# 대학 수학 문제 플랫폼 · STEP 0

> **읽는 법** · 처음에는 아래 첫 실행 명령부터 따라 하세요. 보고서를 읽는 데 DB 비밀번호는 필요하지 않습니다.

이 저장소의 기준은 PJ.zip의 선형대수 데이터다. 62개 유형의 문제 생성 및 검증 코드와 620개 비공개 Preview가 있다. 행렬식·RREF·SVD의 계산 기반 해설을 미리 볼 수 있다. 전체 사용자 서비스와 자동 공개는 이후 단계에서 구현한다.

## 첫 실행

> **읽는 법** · 명령은 app과 scripts 폴더가 보이는 위치에서 실행하세요. summary.json에서 errors와 warnings를 먼저 확인합니다.

프로젝트 루트에서 다음을 실행한다. 첫 명령은 표준 라이브러리만 사용하며 데이터베이스에 접속하지 않는다.

```powershell
python -m scripts.problems.common.catalog_audit
Get-Content -Raw -Encoding UTF8 reports/step0/summary.json
```

원본 기준 결과는 REVIEW다. 620문항의 사본이 현재 기본 템플릿과 다른 상태다. 해시 비교는 수학적 정답 판정과 별개다. 상세한 해석과 수정 절차는 [버전 정책](server/docs/version_policy.md)을 참고한다.

## 개발 환경

> **읽는 법** · 이미 Conda를 이용하고 있다면 첫 방법을 선택하세요. 두 환경을 모두 만들 필요는 없습니다.

Python 3.13을 대상으로 작성했다. 기존 환경을 보존하려면 새 환경을 만든다. 아래 두 방식 중 하나를 선택한다.

```powershell
conda env create -f environment.yml
conda activate math-kb-step0
```

Conda 없이 서버 및 선형대수 점검만 할 때는 다음과 같이 실행한다. 이 환경은 임베딩 모델과 Spark를 설치하지 않는다.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_step0.py -v
```

Conda 환경에서는 다음과 같이 점검한다.

```powershell
python -m pip check
python -m server.api.config offline
python -m unittest discover -s tests -p test_step0.py -v
```

## 문서

> **읽는 법** · 용어가 낯설면 데이터 사전, REVIEW가 나왔다면 버전 정책부터 읽으세요.

- [서버 설정과 테스트](server/README.md)
- [시스템 구조](server/docs/architecture.md)
- [서비스 계약](server/docs/service_contract.md)
- [데이터 사전](server/docs/data_dictionary.md)
- [파일 저장 정책](server/docs/storage_policy.md)

기존 생성 명령과 SQL은 변경하지 않았다. 전체 테스트에는 DB를 이용하는 항목이 있으므로 STEP 0에서는 위의 지정 테스트만 실행한다. 새 배포 파일은 허용된 파일만 모아 만들고 .env를 포함하지 않는다.
