from api.database import connect_database


def main() -> None:
    with connect_database() as connection:
        # 기존 KB 테이블 두 개와 벡터 검색 인덱스가 있는지 확인한다.
        # to_regclass()는 지정한 이름이 없으면 NULL을 반환한다.
        objects = connection.execute("""
            SELECT to_regclass('kb.concepts'),
                   to_regclass('kb.concept_chunks'),
                   to_regclass('kb.idx_concept_chunks_embedding_hnsw')
        """).fetchone() # fetchone(): SQL 조회 결과에서 다음 행 한 개를 가져오는 method

        # pgvector가 설치돼 있으면 설치된 스키마와 버전을 가져온다.
        vector = connection.execute("""
            SELECT n.nspname, e.extversion
            FROM pg_extension AS e
            JOIN pg_namespace AS n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector'
        """).fetchone()

    # 조회 결과를 알아보기 쉽게 표시한다.
    labels = ("개념 테이블", "청크 테이블", "벡터 인덱스")
    for label, value in zip(labels, objects):
        print(f"{label}: {value or '없음'}")

    if vector is None:
        print("pgvector: 없음")
    else:
        schema, version = vector
        print(f"pgvector: {schema} 스키마, 버전 {version}")


# 모듈로 실행했을 때 점검을 시작한다.
if __name__ == "__main__":
    main()


# 첫 번째 쿼리는 기존 수학 지식베이스의 테이블과 인덱스가 있는지 확인
# 두 번째 쿼리는 pgvector의 설치 위치와 버전을 확인