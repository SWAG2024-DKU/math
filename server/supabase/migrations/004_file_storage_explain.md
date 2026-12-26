# 004_file_storage.sql 노트 정리

- **비공개 버킷을 만든다.** `storage.buckets`에 학습 자료용 `learning-assets`를 등록한다. `public = false`로 설정해 파일 접근에 Storage 권한 정책을 적용한다. 파일마다 최대 5 MiB로 제한하고 PDF, PNG, JPEG의 MIME 유형을 허용한다. [Supabase 버킷 생성 문서](https://supabase.com/docs/guides/storage/buckets/creating-buckets)
- **조회 범위를 버킷과 사용자 기준으로 제한한다.** `FOR SELECT`의 `USING`은 `learning-assets` 버킷의 파일에 적용한다. 관리자에게는 버킷의 파일 조회를 허용하고, 학생에게는 경로 첫 부분이 본인의 UUID인 파일만 허용한다. `(storage.foldername(name))[1]`은 파일 경로의 첫 번째 폴더 이름을 가져온다. [Supabase 경로 도우미 함수](https://supabase.com/docs/guides/storage/schema/helper-functions#storagefoldername)
- **관리자 판단을 재사용한다.** `002_access_policies.sql`에서 정의한 `problem_bank.is_admin()`을 호출해 문제은행과 파일 저장소에서 동일한 관리자 기준을 적용한다.
- **업로드할 파일을 검사한다.** `FOR INSERT`의 `WITH CHECK`는 관리자 여부, 대상 버킷, 새 객체의 경로를 검사한다. 정규식은 `학생UUID/파일버전UUID.확장자` 형태만 허용한다. 확장자는 `pdf`, `png`, `jpg`로 제한한다. [Supabase Storage 접근 제어](https://supabase.com/docs/guides/storage/security/access-control)
- **파일 버전을 경로로 구분한다.** 같은 자료를 수정해 올릴 때는 학생 UUID 아래에 새 파일 버전 UUID를 사용한다. 이 마이그레이션은 조회와 신규 등록 정책을 설정한다.
- **버킷 등록과 정책 생성을 한 트랜잭션에 묶는다.** 중간에 실패하면 설정이 일부만 적용되는 상황을 방지한다.
