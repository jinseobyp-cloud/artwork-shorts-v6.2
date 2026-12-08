# 수집 스크립트 사용

공식 API 확인일: 2026-11-26. 다운로드는 권리 승인·콘텐츠 판정과 별개다.
출처 메타데이터와 최종 사용 파일을 보존하고 변경된 API는 공식 문서로 확인하라.

## 명령과 프로젝트 연결

`ART_SHORTS_SKILL`은 SKILL.md가 있는 실제 폴더, `ART_SHORTS_PROJECT`는 작업 폴더다.
다음 검색어는 사용 예시이며 인물화 요구에 항상 적합한 추천은 아니다.

```bash
python3 "$ART_SHORTS_SKILL/scripts/acquire.py" search-art --provider met --query "Wheat Field with Cypresses" --limit 3 --out "$ART_SHORTS_PROJECT/research/met-search.json"
python3 "$ART_SHORTS_SKILL/scripts/acquire.py" fetch-art --provider met --id 436535 --out-dir "$ART_SHORTS_PROJECT/media/artwork"
python3 "$ART_SHORTS_SKILL/scripts/pipeline.py" import-art --project "$ART_SHORTS_PROJECT/project.json" --asset "$ART_SHORTS_PROJECT/media/artwork/asset.json"
```

`fetch-art`는 원본 이미지, 정확한 메타데이터 응답, `.source.json` 출처 기록,
정규화 `asset.json`을 저장한다. `asset.json` 경로는 **자산 폴더 기준**이다.
`import-art`로 프로젝트 상대경로로 변환하고 기존 프로젝트 백업을 남겨라.
기존 작품이 연결되어 있으면 의도적인 교체 때만 `--replace`를 사용하라.
교체 시 이전 작품의 해설·컷·검토를 초기화하며 음악은 보존한다.
이 과정은 `rights.status`를 `pending`으로 남기고 어떤 승인도 생성하지 않는다.

## 제공처

| 제공처 | 검색·다운로드 | 제한·검토 |
|---|---|---|
| Met | `--provider met`; 숫자 작품 ID | `isPublicDomain:true`와 원본 이미지 URL 필수 |
| AIC | `--provider aic`; 숫자 작품 ID | `is_public_domain:true`, 이미지 ID, IIIF 정보 확인 |
| Commons | `--provider commons`; page ID 또는 정확한 `File:` 제목 | 파일별 출처·저작자·라이선스 확인, 명확한 PD/CC0만 자동 수집 |

[Met 공식 API](https://metmuseum.github.io/)는 검색을 `/public/collection/v1.1/search`
페이지 방식으로 변경했다. `offset`, `limit`을 사용하고 상세는 기존
`/public/collection/v1/objects/{id}`다. 오래된 v1 검색 코드를 복사하지 마라.

[AIC 공식 문서](https://api.artic.edu/docs/#image-sizes)는 큰 공개 이미지 폭으로
1200/1686px를 안내한다. 스크립트는 IIIF 원본 치수와 maxWidth/maxHeight/maxArea,
문서의 크기 단계를 고려한다. 1686px 다운로드를 더 큰 원본이라 부르지 마라.
타이트한 얼굴 확대에 부족하면 Met 등 더 큰 합법적 출처나 넓은 컷을 선택하라.
메타데이터의 CC0를 이미지 전체에 적용하지 마라.

[Commons 재사용 안내](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia/en)
에 따라 원출처도 대조하라. 자동 수집기는 CC-BY/SA/NC/ND·모호한 기록을 제외한다.
명확한 CC-BY-4.0 자산을 별도 검토해 사용할 때는 적법한 원본 직접 URL과 증거를
`download-media`/`capture-evidence`로 확보하고 프로젝트를 직접 작성하라.

## 음원과 증거

```bash
python3 "$ART_SHORTS_SKILL/scripts/acquire.py" download-media --url "$ART_SHORTS_VERIFIED_FILE_URL" --out "$ART_SHORTS_PROJECT/media/music.mp3" --max-mb 100
python3 "$ART_SHORTS_SKILL/scripts/acquire.py" capture-evidence --url "$ART_SHORTS_LICENSE_URL" --out "$ART_SHORTS_PROJECT/evidence/music-license.html"
```

URL 변수에는 실제로 확인한 공식 파일·라이선스 URL을 넣어라. 예제 URL을 실제
출처로 기록하지 마라. `download-media`는 파일 시그니처를 확인하지만 음질·
권리·Content ID를 판정하지 않는다. YouTube/Googlevideo 영상 추출과 스트리밍
플레이리스트 다운로드를 지원하지 않는다. `capture-evidence`는 응답 본문 하나를
보관하며 JavaScript 실행이나 연결 파일/스크린샷 수집은 하지 않는다.

## 캐시와 제한

동일 URL·크기·SHA-256·출처 sidecar가 모두 맞으면 다시 다운로드하지 않는다.
증거를 갱신할 때는 새 경로를 사용하고 기존 증거를 덮어쓰지 마라. 추후 검토자가
쓴 메모가 있는 동일 `asset.json`은 보존한다. 서명 URL은 로컬 증거에만 보관하고
대화·공개 설명문에는 토큰 없는 공식 작품/곡 페이지를 사용하라.

검색 기본 6개/최대12개, JSON8MiB, 이미지100MiB/80메가픽셀, 증거20MiB,
미디어 기본100MiB/명시적 상한512MiB다. 첫 페이지에서 제외된 후보를 끝없이
보충하지 않는다. 요청은 한 프로세스에서 약 1초 간격으로 실행한다.
타임아웃은 오류로 보고하고 403/차단을 우회하는 경로를 찾지 마라. 연결이 안되면
공식 제공처의 다른 확인 가능한 후보나 적법하게 받은 로컬 파일을 사용하라.
