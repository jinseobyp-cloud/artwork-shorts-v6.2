# 이미지·음원 권리와 YouTube 정책

공식 자료 확인일: **2026-11-26**. 제작 시 개별 자산의 현재 권리 표시를 다시 확인한다.
정책이 관련된 결정을 내릴 때 아래 공식 원문도 재확인하고 확인일을 기록한다.
이 문서의 **정책 사실**과 **더 엄격한 기본 운영 필터**를 구분한다.
상태·필드 계약은 [manifest.md](manifest.md)를 따른다.

## 목차

1. 권리 검증과 증거
2. 이미지 출처
3. 음원 탐색과 이용
4. YouTube 정책 사실
5. 더 엄격한 기본 운영 필터
6. 글꼴과 출고 기록

## 1. 권리 검증과 증거

- 공개 열람·무료 다운로드·오래된 작품이라는 사실만으로 이용 권리를 인정하지 않는다.
- 원작과 디지털 복제 이미지의 권리를 각각 확인한다. 음악은 작곡·편곡과 실제 녹음물의 권리를 분리한다.
- 이미지의 `work_rights`와 `reproduction_rights`는 각각 확인한 후에만 `verified`로 기록한다.
- 권리 통과는 실제 증거 검토로 수행한다. 사용자에게 불명확한 권리의 승인을 맡기거나 추정 동의를 받지 않는다.
- 확인 중인 `rights.status`는 `pending`으로 유지한다. 증거를 읽고 이용 범위를 확인한 뒤에만 `verified`로 바꾼다.
- `basis`는 `CC0`, `Public-Domain`, `CC-BY-4.0`, `YouTube-Audio-Library`, `Explicit-License` 중 실제 근거를 쓴다.
- 기본 작업에서는 CC-BY-SA, NC, ND, 출처 불명, 조건이 모호한 자산을 제외하고 다른 자산을 찾는다.
- `commercial_use:true`, `derivatives:true`는 상업 영상 사용과 필요한 편집이 허용됨을 확인한 경우에만 기록한다.
- `territory_review:"verified"`와 `territory_note`에 원작·복제물의 근거, 출처 국가와 배포 범위 검토를 설명한다.
- 기관의 미국 내 PD 판정을 전 세계 판정으로 자동 확장하거나, 작가 사망 연도 하나로 권리를 계산하지 않는다.
- `attribution_required`, `attribution`, `license_url`을 채운다. 필요한 표기문은 최종 `publish.description`에 포함한다.
- 권리를 확인할 수 없거나 다운로드가 막히면 검증 가능한 다른 무료 자산을 선택한다. 차단 우회나 미확인 복제본을 쓰지 않는다.

### 증거 보존

프로젝트의 `evidence/`에 공식 라이선스·작품 페이지·API 응답의 정확한 로컬 사본 또는 스크린샷을 남긴다.
원문 대신 에이전트가 작성한 요약만 저장하지 않는다. 필요한 경우 원문과 별도로 출처 설명을 덧붙인다.
각 `rights.evidence` 항목은 `{path, sha256, url, retrieved_at}`을 포함한다.
`path`는 프로젝트 상대경로, `sha256`은 실제 저장 파일의 해시, `retrieved_at`은 실제 조회 시각이다.
검색 결과 제목·음원 크레딧·검색 썸네일·다운로드 성공만으로 증거 검토를 완료하지 않는다.
원본 이미지·음원의 파일 해시를 기록하여 검증한 자산과 실제 렌더링 자산을 연결한다.
권리 기록에는 자산명·저작자·원출처·라이선스 버전·허용 범위·필수 표기·확인일·증거 경로·미해결 사항을 남긴다.
공식 근거가 없으면 증거를 만들거나 `verified`를 채워 렌더러의 검사를 통과시키지 않는다.

## 2. 이미지 출처

### The Met

- [Open Access 정책](https://www.metmuseum.org/policies/image-resources)은 지정된 이미지에 CC0를 적용한다.
- 개별 작품의 Open Access 표시와 해당 다운로드 이미지를 확인한다. 사이트 전체 이미지가 CC0인 것은 아니다.
- [공식 FAQ](https://www.metmuseum.org/policies/frequently-asked-questions-image-and-data-resources)에 따르면 OA 이미지는 상업 이용도 가능하고 크레딧은 의무가 아니지만 권장된다.
- 소장품 데이터의 CC0 표시와 실제 이미지의 권리 표시를 혼동하지 않는다. 상표·초상 등 별도 권리가 있으면 함께 검토한다.
- 작가, 작품명, 연도, 소장 기관, 작품 URL을 출처로 남긴다.

### Art Institute of Chicago

- [공식 API 문서](https://api.artic.edu/docs/)의 `is_public_domain:true`를 후보 필터로 사용하고 개별 이미지의 권리 표시도 확인한다.
- IIIF에 비퍼블릭도메인 이미지도 있으므로 이미지 URL이 작동한다는 이유로 이용하지 않는다.
- [공식 데이터 저장소](https://github.com/art-institute-of-chicago/api-data/blob/main/README.md)는 메타데이터의 라이선스가 이미지·미디어에 적용되지 않는다고 명시한다.
- [이미지 이용 정책](https://www.artic.edu/image-licensing), [Open Access 이미지](https://www.artic.edu/open-access/open-access-images), 개별 작품의 CC0/Public Domain 표시를 근거로 보존한다.
- 위 웹 정책 본문은 2026-11-26 조사에서 403이었다. 확인되지 않은 내용을 읽은 것처럼 쓰거나 AIC 전체를 CC0로 판정하지 않는다.
- 최신 정책·개별 권리 근거를 확보할 수 없으면 다른 공식 기관의 명확한 무료 이미지로 전환한다.

### Wikimedia Commons

- [공식 재사용 안내](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia/en)에 따라 파일 설명 페이지의 저작자·원출처·라이선스·버전·조건을 확인한다.
- Commons는 각 파일의 권리 정확성을 보증하지 않는다. 가능하면 연결된 소장 기관·권리자의 원출처와 대조한다.
- 위키백과 본문의 라이선스나 Commons 사이트의 일반 안내를 개별 이미지 라이선스로 대체하지 않는다.
- 기본적으로 명확한 PD/CC0 파일을 우선한다. CC-BY-4.0은 상업적 편집 가능 범위와 저작자·라이선스 링크·변경 표시를 이행한다.
- 동일 작품이라도 다른 촬영본·복제본의 조건을 옮겨 적용하지 않는다.

## 3. 음원 탐색과 이용

### 탐색 순서

1. 사용자가 지정·제공한 음원이 있으면 해당 파일에 연결되는 권리 증거부터 검토한다. 제공 자체를 허락의 증거로 간주하지 않는다.
2. 직접 이용 가능한 [YouTube Studio Audio Library](https://www.youtube.com/audiolibrary)에서 무료 곡을 찾고 공식 다운로드·라이선스를 확보한다.
3. 접근이 막히거나 적합한 곡이 없으면 Commons 또는 권리자의 공식 배포처에서 파일별 PD/CC0 녹음을 찾는다.
4. 명확한 CC-BY-4.0 또는 무료 `Explicit-License` 녹음으로 범위를 넓혀 상업 영상·동기화·편집 조건을 검증한다.
5. 근거가 불명확한 곡은 버리고 다른 후보를 찾는다. 합법적으로 확보 가능한 후보가 전혀 없으면 `plan --draft`의 정지 스토리보드와 부족한 근거를 보존한다. 현재 엔진은 BGM 권리 미검증 상태의 영상 렌더를 허용하지 않으므로 완성 영상으로 보고하지 않는다.

### 반드시 구분할 것

- [미국 저작권청](https://www.copyright.gov/engage/musicians/)은 작곡과 녹음을 별도 저작물로 설명한다. 고전 곡의 현대 연주·음반이 자동으로 PD가 되지 않는다.
- `music.rights`에는 `composition_rights:"verified"`, `recording_rights:"verified"`, `sync_allowed:true`를 실제 근거가 있을 때만 기록한다.
- `content_id_status`는 `no_known_claim`, `claim_cleared`, `unknown`, `active_claim` 중 관찰한 상태를 쓴다.
- `content_id_note`에 판단 근거와 확인 범위를 쓴다. 청구 여부를 보지 못했으면 `unknown`이며 무청구로 바꾸지 않는다.
- `unknown`은 저작권 허락의 부재와 동일하지 않지만 경고를 남긴다. 이후 업로드가 허용되면 Studio 검사 결과를 별도로 확인한다.
- 무료·royalty-free·no copyright라는 제목, 음악 크레딧, 타인의 영상 사용 사실은 라이선스 증거가 아니다.
- 참고 영상의 `Beanie · Chezile` 표시는 그 녹음물을 새 영상에 재사용할 허락으로 취급하지 않는다.
- 필요한 권리를 짧은 사용 시간, 출처 표시만으로 대체하거나 피치·속도 변경으로 Content ID를 회피하지 않는다.

### Audio Library와 길이 규칙

- [공식 Audio Library 안내](https://support.google.com/youtube/answer/3376882?hl=en)에 따르면 CC 트랙은 제공된 표기문을 영상 설명에 넣어야 한다.
- `Attribution not required` 트랙도 해당 다운로드 라이선스를 보존한다. 자동 음악 정보란은 필수 출처 표기를 대신하지 않는다.
- 공식 안내는 이 라이브러리의 저작권상 안전한 다운로드 음원이 Content ID 청구 대상이 되지 않는다고 설명한다. 다른 음악 채널·라이브러리에 확대 적용하지 않는다.
- Shorts 제작 도구의 **Shorts Audio Library**와 **Studio Audio Library**를 구별한다. 앱 내 인기곡의 선택 가능 여부를 외부 편집용 음원 허락으로 해석하지 않는다.
- [공식 3분 Shorts 안내](https://support.google.com/youtube/answer/15424877?hl=en)에 따르면 **1분 초과** Shorts의 활성 저작권 청구는 수동 청구를 포함해 전 세계 차단·재생 불가·수익화 불가를 일으킨다.
- 차단 자체로 채널 벌점이 생기는 것은 아니지만 `active_claim` 곡은 기본 제작에서 교체한다. 1분 이하도 음악 권리 확인을 생략하지 않는다.

## 4. YouTube 정책 사실

### 게시 허용과 연령 제한

- [누드·성적 콘텐츠 정책](https://support.google.com/youtube/answer/2802002?hl=en)은 회화·삽화·연출에도 적용된다.
- 교육·다큐멘터리·과학·예술 목적의 불필요하게 선정적이지 않은 표현은 예외가 가능하지만, 허용된 콘텐츠도 연령 제한될 수 있다.
- 신체 부위의 강조, 선정적 맥락, 표현 지속 시간 등을 본다. 명화라는 이유만으로 허용·연령 제한 면제를 단정하지 않는다.
- [EDSA 안내](https://support.google.com/youtube/answer/6345162?hl=en)는 맥락 추가가 예외를 보장하지 않는다고 명시한다.
- [폭력·잔혹한 콘텐츠 정책](https://support.google.com/youtube/answer/2802008?hl=en)은 충격·혐오 목적과 폭력 선동을 금지한다. 예술적 예외와 연령 제한은 별개다.
- 폭력 표현의 교육적 맥락은 영상 화면·음성 안에 있어야 하며 제목·설명만으로 충분하지 않다. 일부 소재는 맥락이 있어도 예외가 없을 수 있다.

### 광고와 채널 수익화

- [광고 친화성 지침](https://support.google.com/youtube/answer/6162278?hl=en)은 영상·제목·썸네일·설명·태그에 적용된다.
- 일부 비선정적 예술 누드는 광고 허용 사례가 있지만, 식별 가능한 성기·성행위가 있는 고전미술 등은 제한 광고 사례다. 심한 폭력도 제한·광고 불가가 될 수 있다.
- [채널 수익화 정책](https://support.google.com/youtube/answer/1311392?hl=en)은 해설·서사·교육 가치가 거의 없는 이미지 슬라이드쇼, 반복 템플릿·대량 제작을 문제 삼는다.
- 2025-07-15의 inauthentic content 명칭 변경을 AI 사용 여부만의 규칙으로 해석하지 않는다. 재사용 심사는 저작권 허락과 별개다.
- 같은 인트로·아웃트로를 쓰더라도 작품별 내용·논점·해설은 실질적으로 달라야 한다. 팬·줌·음악·짧은 감탄 자막만으로 수익화를 보장하지 않는다.
- 3~5개 포인트마다 실제 화면에 근거한 독자적 설명을 작성한다. `story.original_commentary:true`는 작성·검토 후에만 설정한다.

## 5. 더 엄격한 기본 운영 필터

아래는 YouTube가 해당 작품을 모두 금지한다는 뜻이 아니다. 일반 감상용 Shorts를 위한 이 스킬의 보수적인 기본값이다.

- 원본 **전체**를 실제로 보고 가장자리·작은 배경 인물까지 검사한다. 마지막 전체 작품 고정 샷에서 노출될 부분도 모두 포함한다.
- `reviews.policy.risks`의 `nudity`, `sexualization`, `sexualized_minors`, `graphic_violence`, `non_graphic_violence`, `disturbing`, `hate_symbols`, `self_harm`을 각각 판정한다.
- 판정은 `unknown`, `none`, `present`만 쓴다. 하나라도 `present`면 기본 후보에서 제외하고 다른 작품을 선택한다. 모호하면 `unknown`을 유지한다.
- 누드 인물, 성적 행위·신체 부위 강조, 성폭력, 피·절단·고문·사체, 아동의 고통, 혐오 상징, 자해 장면은 특히 확인한다.
- `reviews.policy.status`는 실제 전체 이미지 검토와 모든 위험 항목의 `none` 확인 후에만 `pass`로 설정한다. 불확실하면 `pending`으로 둔다.
- `reviewer`, `checked_at`, `image_sha256`, `full_image_reviewed`, `notes`, `official_urls`에 실제 검사 내용을 남긴다.
- 블러·모자이크·크롭으로 정책 검사를 피하거나 마지막 전체 화면만 빼서 통과시키지 않는다. 마지막에 작품 전체를 보여줄 수 있는 다른 작품을 고른다.
- 스토리보드에서는 고정 크롭 영역·컷 전환·썸네일·자막·마지막 전체 화면을 재검토한다. 순수한 미술 감상 크롭도 민감 부위를 중심으로 만들지 않는다.
- `reviews.storyboard`의 실제 계획 해시와 검토 항목을 확인하고, 최종 파일은 끝까지 재생한 뒤에만 `reviews.final`을 기록한다.
- 권리 검증·정책 검토·광고 적합성·채널 수익화·업로드 권한을 하나의 승인으로 합치지 않는다. 제작 권한만으로 게시하지 않는다.

## 6. 글꼴과 출고 기록

- 시스템에 설치된 한글 글꼴 중 영상 렌더링·상업 이용 조건을 확인한 것을 먼저 사용한다. 설치 사실은 파일 재배포 허락이 아니다.
- 글꼴 파일을 결과물·프로젝트 패키지에 임의로 복사하지 않는다. 필요한 경우 [Noto CJK의 공식 OFL 라이선스](https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE) 등 명확한 배포본을 사용한다.
- [OFL 공식 FAQ](https://openfontlicense.org/ofl-faq/)는 영상 타이틀 등 제작물 이용을 허용한다. 글꼴 파일 자체를 재배포하면 해당 저작권 고지와 OFL 조건을 보존한다.
- `output.font_path`와 글꼴 이름·버전·라이선스·확인 출처를 권리 기록에 남긴다. OFL 글꼴로 만든 영상 전체를 OFL로 공개할 필요는 없다.
- 출고 전에 이미지·음원 해시, 증거 파일, 필수 표기문, 정책 검토, 실제 최종 재생 기록의 일치를 확인한다.
- [YouTube 저작권 안내](https://support.google.com/youtube/answer/2797466?hl=en)는 PD·허락·CC·공식 음원을 사용해도 저작권 문제 회피를 보장하지 않는다고 명시한다.
- 결과는 수행한 검증과 남은 제한을 그대로 설명한다. 자동 저작권 승인·YouTube 승인·무청구·광고 수익을 보장하지 않는다.
