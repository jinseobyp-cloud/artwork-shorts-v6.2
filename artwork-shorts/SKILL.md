---
name: artwork-shorts-v6.2
version: 6.2
description: >
  고전 명화·타로카드·역사적 사진·명반 앨범 자켓·영화 포스터·고전 책표지·빈티지 악보·우표 등
  전 시각 아카이브를 단일 코어 엔진으로 처리하는 V6.2 본질 우선(Essence-First) 듀얼 내러티브 마스터 스킬.
  V5.2~V6.1의 Pillow+fonttools+FFmpeg 무래퍼 엔진, 7대 카테고리 프로파일, 저작권 4중 분리 검증,
  원소스 3포맷(쇼츠/4:5 캐러셀/16:9 4K 컬렉션 롱폼), 3단계 언어 분리 운영, ambient_blur_bg 풀블리드를 100% 계승하면서,
  작품의 영혼에 따라 ① 서정 시네마 엔진(--narrative-mode lyrical_cinema: story_bible 심층 해부, 4대 정서 아크,
  스토리 우선 가변 러닝타임 30~55초, 12자 족쇄 해제 및 720px 물리 안전박스 시네마 타이포, 무그래픽 macro_proof,
  pure_score + BGM 무드 정합성 가드 + 클라이맥스 음악 동기화, 6~10초 gallery_linger 도록, Gate 16 문학성 검증)과
  ② 미스터리 훅 엔진(--narrative-mode mystery_hook: 기존 V6.1 0~2.2초 훅·벡터 Aha! 증명·kinetic_foley·stamp_loop)을
  완벽히 분리 구동한다. TTS·생성형 이미지 변형·자동 업로드는 금지한다.
---

# 멀티 아카이브 본질 우선 듀얼 내러티브 엔진 V6.2 (`artwork-shorts-v6.2`, version `6.2`)

단 한 장의 4K 원본 마스터 이미지로 **작품의 본질(이야기·진실·감정)을 단 하나도 생략하지 않는 단편 영화급 쇼츠**를 제작한다. 모든 작품을 하나의 클릭베이트 공식에 우겨넣지 않고, 명화·역사 사진·타로·고전 문학처럼 여운과 서사가 생명인 작품은 **`lyrical_cinema` (서정 시네마 모드)**로, 영화 포스터·앨범 자켓처럼 숨은 착시와 이스터에그가 핵심인 작품은 **`mystery_hook` (미스터리 훅 모드)**로 분기해 제작한다. 동일한 프로젝트 데이터에서 **① 3개 언어(`ko`, `ja`, `en`) 하이브리드 7단 문학·질문형 고정댓글·설명란·제목**, **② 4:5 인스타그램 캐러셀**, **③ YPP 시청 시간·고단가 수익화용 16:9 4K 컬렉션 합본 롱폼**까지 일괄 산출한다.

---

## 0. V6.2 본질 우선 대헌장 (Essence-First Hierarchy — 최상위 헌법)

본 스킬의 모든 기획·대본·렌더링·QA 판단은 아래 **3단계 절대 위계**를 따른다. 하위 계층의 수치가 상위 계층의 완성도를 훼손할 경우, **반드시 하위 규격을 양보하고 상위 본질을 지킨다.**

1. **제1원칙 — 본질 (절대 타협 불가: 이야기 · 진실 · 감정의 완결성)**
   - *"이 영상을 끝까지 본 시청자의 가슴에 단 하나의 선명한 진실과 여운이 남는가?"*
   - 러닝타임이나 글자 수를 맞추기 위해 작품의 핵심 상징, 인물 서사, 결정적 시각 단서, 구원의 디테일을 생략하는 행위를 엄격히 금지한다.
   - 시청자가 스스로 전율하게 **'보여주고(Show)'**, 영상이 먼저 `걸작이죠`, `위대하죠`라고 **'설명하지(Tell)' 않는다.**
2. **제2원칙 — 감각적 조화 (본질을 증폭하는 연출: 시선 · 호흡 · 음악)**
   - 영상의 총 길이, 컷의 체류 시간, 자막의 길이, 엔딩의 여운은 기계적 상한선이 아니라 **시청자가 문장을 읽고 그림 속 디테일을 응시하며 감정을 흡수하는 호흡**이 결정한다.
   - 음악은 배경 소음이 아니라 **제2의 대본**이다. 작품의 시대·온도·정서와 충돌하는 BGM은 어떤 기술 점수를 받아도 즉시 폐기한다.
3. **제3원칙 — 비본질 (순수 안전장치로만 작동하는 기술 제약)**
   - `HARD FAIL`은 오직 **① 저작권·유튜브 정책 안전, ② 모바일 UI(상·우·하단) 물리적 가림 방지, ③ 원본 화질 훼손·레터박스 방지, ④ 오디오 클리핑·무음 오류 방지, ⑤ `story_bible` 핵심 디테일 누락 및 문학성 파괴(메타 평가어·어미 반복) 방지**에만 작동한다.

---

## 기본 실행 규칙 (3단계 한국어 우선 · 채널 분리형 `en`/`ja` · 언어별 변주 컴팩트 캐러셀 — 최우선 적용)

1. **1단계 — 한국어(`ko`) 쇼츠 버전만 먼저 자동 제작**:
   - 사용자가 별도 언어·캐러셀·롱폼을 먼저 요청하지 않는 한, 작품 성격에 맞는 기본 내러티브 모드를 선택해 한국어 버전을 먼저 제작한다:
     - **서정·스토리 중심 (`painting`, `historical_photo`, `tarot`, `book_cover`)**:
       `render.py --lang ko --category <cat> --narrative-mode lyrical_cinema --pacing-mode story_first --ending-mode gallery_linger --audio-mode pure_score`
     - **착시·이스터에그 중심 (`movie_poster`, `album_cover`, `stamp`, 착시형 `book_cover`)**:
       `render.py --lang ko --category <cat> --narrative-mode mystery_hook --pacing-mode viral_depth --ending-mode stamp_loop --audio-mode kinetic_foley`
   - `pipeline.py preflight` 요건에 따라 `locales/{ko,ja,en}.json` 기본 로케일 팩을 갖추되, 최종 출고는 우선 **`final_ko.mp4` + `title_ko.txt` + `description_ko.txt` + `pinned_comment_ko.txt`** 4종 세트와 **`debug_safezone_grid.jpg`**를 완성하고, 완성본 허브 경로인 **`E:\유튜브 쇼츠\완성본\{project}\{lang}\`**(캐러셀은 **`E:\유튜브 쇼츠\완성본\{project}\{lang}\carousel\`**)에 프로젝트별·언어별(`ko`/`en`/`ja`)·캐러셀별로 분리 자동 저장해 보고한다.
   - 4:5 캐러셀(`--carousel-only`) 및 16:9 컬렉션 합본 롱폼(`--format longform_collection`)은 명시 요청 시에만 생성한다.
2. **2단계 — 한국어 완성 보고 후 `en`/`ja` 채널 분리형 버전 필수 질문**:
   > *"이 작품으로 **Cut 1 구도·컷 순서·BGM을 다르게 변주한 영어(`en`)·일본어(`ja`) 채널 분리형 버전**도 생성해 드릴까요? (작품이 모이면 **16:9 4K 컬렉션 합본 롱폼** 제작도 가능합니다.)"*
   - 사용자가 영어(`en`)·일본어(`ja`) 생성을 요청하면 단순 자막 번역 복제가 아니라 **Cut 1 구도·중간 컷 순서·BGM 트랙을 한국어판과 다르게 변주**하여 YouTube 재사용 콘텐츠 정책을 안전하게 회피하는 채널 분리형 버전으로 제작한다.
3. **3단계 — `en`/`ja` 완성 보고 후 언어별 분리형 변주 컴팩트 4:5 캐러셀 필수 질문**:
   > *"한국어(`ko`)·영어(`en`)·일본어(`ja`) 각 언어별로 **기존 MP4와 4:5 크롭 구도·커버 훅·중간 카드 순서를 다르게 변주한 컴팩트형 4:5 캐러셀**도 생성해 드릴까요?"*
   - 생성 시 `render.py --lang <ko|en|ja> --carousel-only --carousel-mode compact --carousel-aspect 4:5`를 실행해 기존 MP4 화면과 다른 변주 프레이밍·카드 순서로 `E:\유튜브 쇼츠\완성본\{project}\{lang}\carousel\`에 언어별 자동 분리 저장한다.

---

## 1. 절대 기술 제약 및 V5.2 / V6.1 하위 호환 원칙 (Architecture Guardrails)

1. **래퍼 라이브러리 절대 금지**: `MoviePy`, `ffmpeg-python` 등 영상 편집용 파이썬 래퍼는 절대 설치하거나 import하지 않는다.
2. **프레임 합성 엔진**: 4K 원본 크롭(경계 `[0.0, 1.0]` 엄격 클램핑), `viewport_spec` 정밀 9:16 매크로 크롭(`LANCZOS`, `max_upscale <= 3.8x`), 미세 줌(`micro_zoom`), 수평 팬(`micro_pan_x` / `cx_start -> cx_end`), `aha_vector_reveal`(`macro_proof` / `outline_trace` 2배 슈퍼샘플링 / `pulse_ring`), 스포트라이트 마스크(씬당 1회 캐싱), 필름 그레인, `ambient_blur_bg` 풀블리드(검은 레터박스 `0px`), 듀얼 타이포그래피(`cinema_lyric` / `impact_54`), 5종 엔딩 조판, 16:9 롱폼 분할 레이아웃까지 모든 프레임은 **`Pillow(PIL)` + `fonttools`**에서 직접 픽셀 생성한다.
3. **인코딩 및 오디오 처리**: `subprocess.Popen` / `subprocess.run`으로 시스템 **`ffmpeg` / `ffprobe`** 바이너리를 직접 호출한다(`rawvideo` 파이프). BGM 클라이맥스 오프셋(`-ss`), 자연 페이드인/아웃, 다중 SFX `filter_complex`(`amix normalize=0`), `sidechaincompress` 덕킹, `-16 LUFS`(쇼츠) / `-18 LUFS`(롱폼·V5.2 호환) 노멀라이징을 처리한다.
4. **금지 항목**: 생성형 AI를 이용한 원본 아트워크 변형 금지, 저품질 자동 AI TTS 생성 금지, 유튜브 자동 업로드 금지.
5. **V5.2 / V6.1 100% 하위 호환 & Windows/OneDrive 안전 출력**:
   - `schema_version` 누락, `5.2`, `6.1`의 기존 `project.json`은 `_normalize_project`로 안전하게 폴백된다. (`schema_version: "6.1"`은 기본 `narrative_mode: "mystery_hook"`으로 자동 매핑, V5.2 `--category tarot --ending-mode micro_catalog --pacing-mode auto` 실행 시 기존 출력 품질 100% 보존).
   - `render.py`의 `_safe_replace`가 OneDrive 동기화 잠금(`WinError 5`) 발생 시 자동 재시도 및 `shutil.copy2` 폴백으로 출고를 보장한다.

---

## 2. 듀얼 내러티브 엔진 & 7대 카테고리 프로파일 매트릭스

### 2.1 듀얼 내러티브 모드 (`--narrative-mode`)

| 항목 | **`lyrical_cinema` (V6.2 서정 시네마 모드)** | **`mystery_hook` (V6.1 미스터리 훅 모드)** |
| :--- | :--- | :--- |
| **주력 대상** | `painting` 기본값 · 서사/상징 중심 `historical_photo`, `tarot`, `book_cover` | `movie_poster`, `album_cover` 기본값 · 착시/이스터에그 중심 `book_cover`, `stamp` |
| **서사 뼈대** | `story_bible` + 4단 정서 아크 (`arc_reversal_grace` 등) | 역피라미드 4막 (`Hook -> Aha! -> Causal -> Twist`) |
| **도입부 (Cut 1)** | 평온한 착각 · 공간감 형성 (`3.0 ~ 5.0초`, 훅 SFX 없음) | `0.00 ~ 2.20초` 미스터리 훅 + `0.00s hook_sfx` |
| **총 러닝타임** | **스토리 완결 우선 소프트 가이드 `30.0 ~ 55.0초`** (`<= 59.5초`만 하드 제한) | `viral_short` `20.0~27.0초` / `viral_depth` `26.0~33.0초` |
| **시각 증명** | **`macro_proof`** (그래픽 링 없이 4K 초근접 매크로 + 미세 줌) | `outline_trace` / `pulse_ring` (2배 슈퍼샘플링 벡터 증명) |
| **컷 전환** | **선명한 하드 컷(Hard Cut)** 기본 + 정서 전환점 `dip_to_black(0.25s)` *(얼굴 겹침 크로스페이드 금지)* | 심리스 하드 컷 / 미세 크로스페이드 |
| **타이포그래피** | **`cinema_lyric`**: `46~48px` 명조/세리프(또는 얇은 고딕), **12자 제한 폐지**, 물리 폭 `<= 720px`, 얇은 외곽선(`1.5~2px`)+부드러운 그림자, 감정 정점 2~3곳만 절제 강조, `series_badge` 기본 OFF | **`impact_54`**: `54px` 단일 고정 굵은 고딕, 한 줄 `<= 12자`, 물리 폭 `<= 700px`, `6~7px` 외곽선, `series_badge` 기본 ON |
| **오디오 모드** | **`pure_score`**: 인공 SFX OFF, BGM 무드 가드 + 클라이맥스 음악 동기화 | **`kinetic_foley`**: 3-Layer SFX + BGM `-16 LUFS` |
| **엔딩 모드** | **`gallery_linger`**: `6.0 ~ 10.0초` (기본 `7.5초`) 순백/웜화이트 도록, `(Public Domain)` 표기 제거 | **`stamp_loop`**: `2.7 ~ 3.0초` 웜화이트 도록 + `0.15초` 심리스 루프 |

### 2.2 7대 카테고리별 시각 · 사운드 · 무드 · 저작권 프로파일 (`--category`)

| `--category` | 기본 `narrative_mode` | 기본 `theme_preset` | 허용 `bgm_mood_tags` | 금지 BGM 장르 (`HARD FAIL`) | 기본 `rights_tier` | 어휘 예외 (`allow_historical_conflict_terms`) |
| --- | --- | --- | --- | --- | --- | --- |
| **`painting`** | **`lyrical_cinema`** | `museum_clean` | `chamber_strings`, `lyrical_piano`, `cinematic_orchestra`, `classical_melancholy`, `baroque_harp` | `trap`, `hiphop_808`, `drill`, `edm_drop`, `glitch_synth`, `cyberpunk`, `heavy_percussion`, `horror`, `thriller`, `dissonant`, `dissonant_drone`, `dark_drone`, `ominous_drone`, `siren`, `suspense`, `tension_strings`, `scary`, `terror` | `public_domain` | `false` |
| **`tarot`** / **`card`** | **`lyrical_cinema`** *(상징·서사)* | `parchment_noir` | `baroque_harp`, `mystic_strings`, `chamber_strings`, `lyrical_piano`, `dark_ambient_acoustic` | `trap`, `hiphop_808`, `edm_drop`, `pop_upbeat` | `public_domain` / `fair_use_commentary` | `false` |
| **`historical_photo`** | **`lyrical_cinema`** | `silver_halide_bw` | `lyrical_piano`, `cinematic_orchestra`, `solemn_cello`, `chamber_strings`, `acoustic_nostalgia` | `trap`, `edm_drop`, `glitch_synth`, `pop_upbeat` | `fair_use_commentary` *(PD 시 전환)* | **`true`** *(역사 팩트 한정)* |
| **`book_cover`** | 작품별 선택 (`lyrical_cinema` / `mystery_hook`) | `parchment_noir` | `lyrical_piano`, `chamber_strings`, `vintage_jazz`, `mystery_strings` | `trap`, `edm_drop`, `cyberpunk` | `fair_use_commentary` *(PD 시 전환)* | `false` |
| **`movie_poster`** | **`mystery_hook`** | `cinema_noir` | `tension_strings`, `noir_pulse`, `cinematic_thriller`, `orchestral_drama` | `pop_upbeat`, `lullaby` | `fair_use_commentary` | **`true`** *(영화 배경 팩트 한정)* |
| **`album_cover`** | **`mystery_hook`** | `vinyl_matte` | `lo_fi_analog`, `indie_instrumental`, `soul_groove_royaltyfree`, `cinematic_ambient` | **원곡·커버 BGM 절대 금지** | `fair_use_commentary` + 원곡 금지 | `false` |
| **`stamp`** | **`mystery_hook`** | `parchment_noir` | `chamber_strings`, `vintage_acoustic`, `mystery_strings` | `trap`, `edm_drop`, `heavy_percussion` | `public_domain` | `false` |

---

## 3. 심층 작품 해부(`story_bible`), 4대 정서 아크 & 문학적 문체 헌장 (Anti-Docent Rules)

`lyrical_cinema` 모드의 대본 작성 전, 반드시 아래 3단계를 먼저 완료해 `project.json`의 `story_bible` 블록에 선언해야 한다. 이 과정을 생략하고 곧바로 컷 자막을 쓰면 표면 묘사(해설지)로 전락하므로 `preflight`에서 검증한다.

### 3.1 Step 1: `story_bible` (절대 생략 금지 핵심 설계도)
1. **`surface_illusion` (표면의 착각)**: 작품을 처음 3초간 훑어본 감상자가 무심코 느끼는 첫인상·평온함·화려함.
2. **`crucial_evidence` (진실의 결정적 증거)**: 그 착각을 단번에 뒤집는 그림 속 시각적 단서(글자, 눈빛, 손끝, 소품, 배경 요소 등). 반드시 4K 초근접 `macro_proof` 컷으로 배정한다.
3. **`backstory_truth` (시대의 상처 · 창작의 진실)**: 화가·모델·역사적 배경 중 시청자의 가슴을 찌르는 가장 인간적인 진실 1~2가지.
4. **`emotional_core` (구원 또는 마지막 여운)**: 비극이나 아이러니를 통과한 뒤 시청자의 마음에 오래 남아야 할 최종 감각·메시지.
5. **`must_include_details` (필수 노출 디테일 ID 목록)**: 본편 컷에서 절대 빠져서는 안 되는 핵심 시각 요소 목록(예: `["blind_sign_macro", "double_rainbow", "closed_eyes_irony", "hand_touching_grass"]`). `preflight`는 이 목록의 모든 ID가 실제 `cuts[].detail_tag`에 100% 매핑되었는지 검사한다.

### 3.2 Step 2: 4대 정서 아크 (`emotional_arc`)
- **`arc_reversal_grace` (서정·구원형)**: `1. 평온한 착각 → 2. 서늘한 반전 → 3. 비극적 대비 → 4. 숭고한 구원` *(예: 밀레이 《눈먼 소녀》)*
- **`arc_silence_tragedy` (침묵·비극형)**: `1. 일상적 정적 → 2. 위화감의 포착 → 3. 감춰진 진실 폭로 → 4. 끝나지 않은 침묵` *(예: 레핀 《아무도 기다리지 않았다》)*
- **`arc_human_irony` (운명·아이러니형)**: `1. 화려한 영광/환희 → 2. 구석의 불길한 징조 → 3. 훗날 밝혀진 잔혹한 운명 → 4. 삶에 대한 묵직한 질문`
- **`arc_mystery_decode` (미스터리·해독형 — `mystery_hook` 전용)**: `1. 0~2.2초 기이함 훅 → 2. 시각적 증명 → 3. 창작 비화·인과 → 4. 풀샷 반전`

### 3.3 Step 3: 문학적 문체 헌장 (Anti-Docent Rules — Gate 16 하드 검증)
1. **담백한 평서형 문어체 (`lyrical_cinema` 기본)**: `~죠`, `~입니다`, `~해보세요` 같은 도슨트/설명조 어미를 지양하고, **`~앉아 있다`, `~알지 못한다`, `~느끼고 있었다`** 같은 시적 평서형 문어체로 호흡을 설계한다.
2. **동일 종결어미 연속 금지**: 모든 모드에서 동일한 종결어미(특히 `~죠`, `~입니다`, `~네요`)가 **2컷 이상 연속** 등장하면 `Gate 16 HARD FAIL`.
3. **공허한 메타 평가어 절대 금지**: 자막 본문에 `걸작`, `명작`, `대작`, `전설`, `위대한`, `놀라운`, `천재적`, `숨겨진 비밀`, `충격적인` 등 작품 바깥에서 평가하는 상투적 수식어를 금지한다 (`Gate 16 HARD FAIL`). 대신 **구체적 감각어**(온기, 풀잎, 감긴 눈, 마른 손가락, 젖은 구두, 녹슨 팻말)로 시청자가 스스로 감탄하게 만든다.
4. **침묵의 여백 (`breathing_cut`) 허용**: 감정이 정점에 달하는 반전 직전이나 클라이맥스 풀샷에서는 자막을 비우거나(`subtitle_ko: ""`) 짧은 1~2어절만 두어, 그림과 음악이 스스로 말할 호흡을 허용한다.

---

## 4. 서사 우선 러닝타임 · 컷 호흡 공식 & 전환 규칙 (`--pacing-mode`)

### 4.1 목적별 페이싱 스위치 (`--pacing-mode`)
| 모드 | 목표 러닝타임 | 운영 원칙 |
| --- | --- | --- |
| **`story_first`** *(V6.2 `lyrical_cinema` 기본값)* | **권장 30.0 ~ 55.0초** *(소프트 가이드, `<= 59.5초`만 하드 제한)* | `story_bible`의 모든 핵심 디테일과 4단 정서 아크가 온전히 숨 쉴 때까지 자르지 않는다. **카테고리별 Tier Cap 폐지.** |
| **`viral_short`** *(`mystery_hook` 초압축)* | 20.0 ~ 27.0초 (`stamp_loop` 2.7s 포함) | 6~7컷, Cut 1 `<= 2.2s`, 초반 완시율 극대화 |
| **`viral_depth`** *(`mystery_hook` 심화)* | 26.0 ~ 33.0초 (`stamp_loop` 3.0s 포함) | 7~9컷, 포스터·앨범 자켓 디테일 심화 |
| **`auto`** *(V5.2 하위 호환 전용)* | V5.2 Tier 매트릭스 자동 판정 | 기존 V5.2 프로젝트 회귀 실행용 |
| **`extended_60s`** | 55.0 ~ 65.0초 | 틱톡 60초+ 수익화 또는 대작 파노라마 심층 해설 |

### 4.2 컷별 체류 시간 산출 공식 (`story_first` 모드)
2~3초 단위의 기계적 분절을 폐지하고, 각 컷은 시청자가 문장을 편안히 읽고 그림 속 디테일을 육안으로 음미할 수 있는 최소 호흡을 보장한다:
$$\text{min\_cut\_sec} = \max\left(2.4,\; \text{공백 포함 글자수} \times 0.14 + \text{시각 인지 여백}(0.8\sim 1.5\text{초})\right)$$
- **도입부(Cut 1)**: 평온한 착각과 정서적 진입을 위해 **`3.0 ~ 5.0초`** 허용. *(V6.2.2 다인물 심리 몽타주 `"pacing_submode": "ensemble_montage"` 선언 시 컷 체류 하한 `max(2.1, 글자수 × 0.10 + 0.6)` 및 Cut 1 `2.4 ~ 4.0초` 허용)*
- **결정적 증거(`macro_proof`) / 반전 컷**: 글자나 표정을 온전히 읽고 충격을 흡수할 수 있도록 **`3.2 ~ 4.8초`** 부여.
- **전환(Transition)**: `lyrical_cinema` 기본값은 **`hard_cut` (`crossfade_sec: 0.0`)**으로 인물 얼굴이 유령처럼 겹치는 잔상을 원천 차단한다. 1막→2막 반전 또는 3막→4막 구원 전환점에서는 선택적으로 **`dip_to_black` (`0.25s`)**을 사용한다.

---

## 5. 크롭 · `visual_fx.py`, 듀얼 타이포(`subtitle_engine.py`) & 5종 엔딩

### 5.1 종횡비 3분기 크롭, `macro_proof`, 중복 구도 방지 & `ambient_blur_bg`
- **엄격 경계 클램핑**: 모든 ROI는 `[0.0, 1.0]` 내부로 클램핑하며, `LANCZOS` 리샘플링 및 `max_upscale <= 3.8x`를 준수한다.
- **종횡비 3분기**:
  - 세로형(`< 0.85`): Cut 1 풀샷 금지(디테일/상반신 구도로 진입), 클라이맥스 풀샷에서만 `ambient_blur_bg`(밝기 22%, 블러 35px, 검은 레터박스 `0px`)로 전체 공개.
  - 정방형(`0.85~1.15`): 세로 크롭 + 수평 팬(`micro_pan_x: 2~4%`), 풀샷 `ambient_blur_bg`.
  - 가로형(`> 1.15`): 세로 100% 채움 핵심 인물·사건 크롭 + 수평 팬, 풀샷과 도록에서만 전체 가로 원본 공개.
- **중복 구도 차단 (`visual_progression_check`)**: 본편 내 서로 다른 컷이 동일한 구도(`IoU > 0.78`)로 무의미하게 반복되는 것을 차단한다. 단, 3막 비극적 대비에서 의도적으로 인물의 눈빛이나 표정으로 되돌아오는 정서적 수미상관 컷은 `intentional_callback: true` 플래그를 명시해 허용한다.
- **`visual_fx.py` 4대 시각 증명 모드 (`aha_reveal.mode`)**:
  1. **`macro_proof` (V6.2 `lyrical_cinema` 기본값)**: 그래픽 링/외곽선 없이 4K 원본의 극단적 매크로 크롭(`vw: 0.22~0.38`) + 미세 켄번즈 줌(`1.00 -> 1.04`) + 선명한 하드 컷만으로 결정적 증거를 화면 가득 제시.
  2. **`soft_spotlight` (V6.2.1 신설 — 미술관 핀 조명)**: 네온 원형 테두리(`stroke`)나 폴리곤 선 없이 지정 좌표 `(x, y)`와 반경 `r` 중심의 **부드러운 가우시안 페더링 원형 빛 영역** 생성. `delay_sec`(기본 `0.45s`) 후 `fade_in_sec`(기본 `0.55s`) 동안 주변부를 부드럽게 누르고(`dim_alpha <= 0.72`) 내부만 미세하게 살려(`inner_brightness <= 1.35`, `inner_contrast <= 1.25`, 극암부 소품 부스트 지원) 시선을 고정. `painting`에서 `macro_proof`와 함께 정식 기본 허용.
  3. **`outline_trace`**: `delay_sec` 후 2배 슈퍼샘플링으로 `outline_points` 점진 드로잉 + 외부 `dim_alpha` 암전 + 내부 `inner_contrast` 부스트.
  4. **`pulse_ring`**: `(x, y, r)` 기반 지속 코어 링 + 이중 확장 펄스 링.
- **V6.2.1 비명화 소재(`category != "painting"`) 100% 기법 개방 원칙**: `historical_photo`, `tarot`, `card`, `movie_poster`, `book_cover`, `album_cover`, `stamp`에서는 `narrative_mode`가 `lyrical_cinema`이더라도 `macro_proof`, `soft_spotlight`, `pulse_ring`, `outline_trace` 4종 시각 기법과 카테고리별 전용 Foley SFX(`camera_shutter`, `film_advance`, `paper_turn`, `woodblock_stamp`, `pencil_trace`, `projector_click`, `needle_drop`, `whoosh_soft` 등)를 100% 제한 없이 사용할 수 있다.

### 5.2 `subtitle_engine.py` — 듀얼 타이포그래피 & 모바일 UI 절대 안전구역

- **공통 절대 안전구역 (모바일 UI 침범 0건)**:
  - 우측 유튜브 버튼(`x: 900~1080px`) 및 하단 캡션/네비게이션(`y: 1480~1920px`) 침범 금지.
  - `adaptive_scrim: "off"` (둔탁한 검은 반투명 박스 금지).
  - 영상 내 단일 폰트 크기 유지(컷마다 크기가 들쭉날쭉해지는 자동 축소 영구 금지).

- **프리셋 A: `cinema_lyric` (V6.2 `lyrical_cinema` 기본값)**
  - **한 줄 12자 족쇄 폐지 → 물리 폭 안전박스 검증**: 글자 수 상한으로 문장을 난도질하지 않는다. 실제 렌더링 폭이 **`max_text_width_px <= 720px`**(중앙 기준 `x: 180~900px`, 우측 UI 안전 여백 `180px` 확보) 이내이고, 자연스러운 의미 단위(어절)로 **최대 2줄**(클라이맥스 한정 3줄 허용, 하단 `y <= 1470px` 준수)에 들어오면 통과한다. (한국어 기준 한 줄 **14~17자** 유려한 산문시 호흡 구현 가능)
  - **폰트 및 크기**: 명조/세리프 계열(`Noto Serif KR SemiBold` / `나눔명조 Bold` / macOS·Windows 로컬 명조 폰트 자동 탐지) 또는 절제된 미디엄 고딕, **`46px ~ 48px`** (스마트폰에서도 또렷한 시인성과 영화적 품격의 균형점).
  - **외곽선 & 그림자**: 만화풍 두꺼운 `6~7px` 테두리 대신 **초박형 외곽선(`stroke_width_px: 1.5~2.0`) + 부드러운 다중 가우시안 드롭섀도우(`soft_cinema_shadow`: offset `(0, 3)`, blur `7px`, alpha `165`)**를 적용한다. 고명도 배경(`Luma > 180`) 구간에서만 그림자 불투명도와 외곽선(`2.5px`)을 미세 보강한다.
  - **색상 절제의 미학 & 붉은 배경 색충돌 가드 (V6.2.2)**: 전 컷 순백 단색 출력을 방지하기 위해 본편 최소 2컷 이상 강조 태그를 적용하며(`min_accent_cuts >= 2`, `allow_monochrome_subtitles: true` 예외), 다인물 2색 온도 대비(`blue: "#7EC8FF"` 환영·인식, `red: "#FF6B63"` 충격·이방인, `gold: "#FFC947"` 핵심 통찰)를 핵심 어절에 절제해 사용한다. 자막 영역 평균 배경색이 붉은 계열(`R > G + 25` and `R > B + 25`)이고 `lock_accent_color: true`가 없으면 `[red]`를 `[gold]`(`#FFC947`)로 자동 치환해 묻힘을 방지한다.
  - **배치 & 상단 배지**: 기본 `y: 62% ~ 68%` (`1190~1305px`, 인물의 얼굴·손끝을 가리지 않도록 컷별 `subtitle_y_override` 적극 활용, `<= 1470px`). `series_badge`는 기본 **`enabled: false`**로 화면 순수성 보존.

- **프리셋 B: `impact_54` (V6.1 `mystery_hook` 기본값)**
  - 기존 V6.1 규격 100% 유지: `54px` 단일 고정 굵은 고딕, 한 줄 `<= 12자`(영어 `<= 24자`), `max_text_width_px <= 700px`, `stroke_width_px: 6` (풀샷 `7px`), `[gold]` `#FFC400` / `[red]` `#FF3B30`, 4축 색충돌 가드, `series_badge` `y_px: 235` ON.

### 5.3 5종 엔딩 모드 (`--ending-mode`)
1. **`gallery_linger` (V6.2 `lyrical_cinema` 기본값, `6.0 ~ 10.0초`, 권장 `7.5초`)**:
   - 클라이맥스 풀샷 직후 순백(`#FFFFFF`) 또는 웜 화이트(`#F7F5F0`) 갤러리 월 위에 작품 전체를 여백 있게 액자 배치하고, 전 구간 아주 느린 연속 줌아웃(`1.02 -> 1.00`, Ease-Out)으로 감상과 댓글 체류를 유도한다.
   - 하단 명판은 미술관 실물 캡션처럼 세리프체 **2~3줄**(① 작품명·연도 `#1A1A1A`, ② 작가명 `#555555`, ③ 선택적 소장 미술관 `#777777`)만 정갈하게 출력한다.
   - **행정·권리 표기 분리 원칙**: `(Public Domain)`, `(Explicit-License)` 등 몰입을 깨는 법무 괄호 문구는 **영상 도록 명판에서 전면 삭제**하고 오직 유튜브 설명란과 `evidence/`에만 기재한다. *(단, Fair Use 저작권사 명시가 법적으로 요구되는 `movie_poster`/`album_cover`는 기존 규정 유지)*
2. **`stamp_loop` (V6.1 `mystery_hook` 기본값, `2.7 ~ 3.0초`)**: 웜 화이트(`#F7F5F0`) 연속 줌아웃(`1.03 -> 1.00`) + 마지막 `0.15초` Cut 1 심리스 루프 크로스페이드.
3. **`micro_catalog` (V5.2 하위 호환, `2.8초`)**: `1.02 -> 1.00` 안착 + 4줄 명판.
4. **`shorts_loop` (A/B 테스트용)**: 화이트 도록 없이 3막 풀샷 출처 캡션 + `0.35초` 루프.
5. **`white_catalog` (6.0초 풀 도록)**: 캐러셀 마지막 장 및 16:9 롱폼 합본 우측 패널 공용.

---

## 6. 저작권 4중 검증 체계 & 듀얼 오디오 엔진 (`audio_mixer.py`)

### 6.1 4중 권리 분리 검증 및 증빙 아카이빙 (`evidence/`)
- 상세 기준은 `references/rights-and-policy.md`를 따른다.
- 모든 프로젝트는 **① 원작 저작권 · ② 디지털 복제물 권리 · ③ 변형적 비평(Fair Use) 근거 · ④ BGM 및 SFX 음원 라이선스** 4가지를 분리 기재하며, SHA-256 해시·해상도·라이선스 스냅샷을 `evidence/`에 보존하고 8대 YouTube 정책 리스크를 `none`으로 검수 기록한다.
- `fair_use_commentary` 작품은 비평 자막 비중 80% 이상을 유지하며, `album_cover` 원곡·커버 BGM 사용 시 `preflight` `HARD FAIL`.

### 6.2 듀얼 오디오 모드 (`--audio-mode`) & BGM 정서 정합성 가드
1. **모드 1: `pure_score` (V6.2 `lyrical_cinema` 기본값)**:
   - 강제 `0.00s hook_hit.wav`, 컷 전환 `whoosh_soft.wav`, `pencil_trace.wav`를 **기본 비활성화(OFF)**한다. (필요 시 `ambient_subtle` 자연음만 `-28dB` 이하로 선택 혼합)
   - **V6.2.1 `subtle_paper_sfx` (아날로그 도록 촉감 옵션)**: `audio.subtle_paper_sfx` 블록을 통해 반전 시작 컷 또는 `gallery_linger` 도록 진입 시점 등 지정된 1~3곳에만 나지막한 종이 넘김음(`assets/sfx/paper_turn.wav`, 기본 `lowpass=f=4500`, 상한 `0.40`)을 선택적으로 혼합할 수 있다. 솔로 피아노·독주 첼로처럼 여백이 넓은 BGM은 `volume: 0.10~0.14`(엔딩 1회 권장), 두터운 현악 앙상블은 `0.28~0.35`를 권장한다. 자극적인 `hook_hit`, `whoosh_soft`, `pencil_trace`는 여전히 OFF를 유지한다.
   - **`bgm_mood_guard` (금지 장르 하드 게이트)**: `audio.bgm_genre_tags`를 카테고리 허용/금지 무드와 대조해, `painting`·서정 모드에 `trap`, `hiphop_808`, `drill`, `edm_drop`, `glitch_synth`, `cyberpunk`, `heavy_percussion` 및 공포·스릴러·드론 계열(`horror`, `thriller`, `dissonant`, `dissonant_drone`, `dark_drone`, `ominous_drone`, `siren`, `suspense`, `tension_strings`, `scary`, `terror`)이 들어가면 즉시 `HARD FAIL`.
   - **`music_sync_markers` (음악-서사 클라이맥스 동기화)**: BGM 트랙 내 고조 지점(`bgm_swell_sec`)과 클라이맥스 지점(`bgm_climax_sec`)을 선언하면, 엔진이 본편의 3막 반전/4막 구원·엔딩 도록 진입 타임스탬프에 맞춰 `bgm_start_offset_sec`(`ffmpeg -ss`)을 자동 역산한다.
   - **서정 다이내믹 라우드니스**: 현악·피아노의 여린 음과 터지는 음의 낙차를 살리기 위해 `loudnorm=I=-16:TP=-1.5:LRA=12`, 자연 페이드인(`0.3 ~ 0.8s`), 엔딩 지수 곡선 페이드아웃(`fade_out_sec: 2.4`, `afade=t=out:st=...:d=2.4:curve=exp`)을 적용한다.
2. **모드 2: `kinetic_foley` (V6.1 `mystery_hook` 기본값 · V6.2.1 비명화 `lyrical_cinema` 전면 개방)**:
   - 기존 V6.1 3-Layer SFX (`0.00s hook_sfx`, `transition_sfx`, `reveal_sfx`) + 카테고리별 전용 Foley SFX(`camera_shutter`, `paper_turn`, `woodblock_stamp` 등) + BGM 원패스 `amix normalize=0`, `-16.0 LUFS / LRA=9`, `0.15s` 루프 테일 페이드. 비명화 소재(`category != "painting"`)는 `lyrical_cinema`에서도 `kinetic_foley`와 `music_sync_markers`를 제한 없이 교차 조합할 수 있다.
3. **모드 3: `docent_voice` (직접 녹음 전용, AI TTS 금지)**:
   - 실제 `assets/voice_{lang}.wav` 존재 시에만 `sidechaincompress`로 BGM `-14dB` 덕킹.

---

## 7. SEO 제목, 하이브리드 고정댓글(`exporters.py`), 원소스 3포맷 & 표준 CLI

- **유튜브 금지 문자 자동 제거 (`sanitize_youtube_text`)**: 제목·설명란·고정댓글에서 `< > ＜ ＞ « » 《 》` 자동 제거.
- **중복 권리 괄호 방지 & 설명란 분리**: `gallery_linger` 영상 명판에서 제거한 `Public Domain` / 소장처 권리 정보는 `description_{lang}.txt`에 정중하고 정확하게 일괄 기재한다.
- **하이브리드 7단 문학·질문형 고정댓글 (`pinned_comment_mode: "hybrid_literary_cta"`)**:
  - 3개 언어(`ko >= 320자`, `ja >= 280자`, `en >= 480자`, 5문단+, 순수 평문, 태그·마크다운 금지): 담백한 오프닝(1) → 시대 공기(2) → 시선·심리 해부(3) → 대비 디테일(4) → 결정적 단서 호명(5) → "하지만" 역설(6) → 철학적 아포리즘 클로징(7) + 한 줄 띄고 작품 맞춤 감상 질문 1줄(`publish.pinned_comment_cta_{lang}`).
- **원소스 3포맷**:
  1. `shorts` (`1080×1920`) + `title_{lang}.txt` + `description_{lang}.txt` + `pinned_comment_{lang}.txt` + `debug_safezone_grid.jpg`
  2. `carousel` (`1080×1350` 4:5, 요청 시, `compact` 10장 이내 + `instagram_caption_{lang}.txt`)
  3. `longform_collection` (`3840×2160` 16:9, 요청 시, 컬렉션 합본 15~25분 + `chapters_{lang}.txt`)

```bash
# 1. 사전 검증 (V6.2 16대 게이트 — lyrical_cinema / mystery_hook 자동 분기)
python "$ART_SHORTS_SKILL/scripts/pipeline.py" preflight --project "$PROJECT/project.json" --require-storyboard

# 2. [V6.2 서정 시네마 기본] 명화·역사 사진·타로·스토리 중심작 (30~55초, pure_score, gallery_linger)
python "$ART_SHORTS_SKILL/scripts/render.py" --project "$PROJECT/project.json" --out "$PROJECT/output" --lang ko --category painting --narrative-mode lyrical_cinema --pacing-mode story_first --ending-mode gallery_linger --audio-mode pure_score

# 3. [V6.1 호환 미스터리 훅 모드] 영화 포스터·앨범 자켓·착시 중심작 (20~33초, kinetic_foley, stamp_loop)
python "$ART_SHORTS_SKILL/scripts/render.py" --project "$PROJECT/project.json" --out "$PROJECT/output" --lang ko --category movie_poster --narrative-mode mystery_hook --pacing-mode viral_depth --ending-mode stamp_loop --audio-mode kinetic_foley

# 4. [V5.2 하위 호환 회귀 모드]
python "$ART_SHORTS_SKILL/scripts/render.py" --project "$PROJECT/project.json" --out "$PROJECT/output" --lang ko --category tarot --ending-mode micro_catalog --pacing-mode auto

# 5. [3단계 별도 요청 시] 언어별 분리형 변주 컴팩트 4:5 캐러셀 / 16:9 4K 컬렉션 합본 롱폼
# python "$ART_SHORTS_SKILL/scripts/render.py" --project "$PROJECT/project.json" --out "$PROJECT/output" --lang ko --carousel-only --carousel-mode compact --carousel-aspect 4:5
# python "$ART_SHORTS_SKILL/scripts/render.py" --collection-dir "$COLLECTION_DIR" --format longform_collection --lang ko --out "$COLLECTION_DIR/output_longform"

# 6. 기술 QA (-16 LUFS & output/debug_safezone_grid.jpg 자동 생성) 및 릴리스 패키징
python "$ART_SHORTS_SKILL/scripts/pipeline.py" qa --project "$PROJECT/project.json" --video "$PROJECT/output/final_ko.mp4" --out "$PROJECT/output/qa.json"
python "$ART_SHORTS_SKILL/scripts/pipeline.py" package --project "$PROJECT/project.json" --video "$PROJECT/output/final_ko.mp4" --qa "$PROJECT/output/qa.json" --out-dir "$PROJECT/release"
```

---

## 8. `pipeline.py` V6.2 16대 검증 게이트 (`preflight` & `qa`)

1. **Gate 1 (무암막 검증)**: `adaptive_scrim == "off"`.
2. **Gate 2 (오디오 & `bgm_mood_guard` 검증)**:
   - `lyrical_cinema` (`pure_score`): SFX 3종 면제, 자연 페이드인(`<= 1.0s`) 허용, **카테고리 금지 BGM 장르(`trap`, `hiphop_808`, `horror`, `thriller`, `dissonant_drone`, `tension_strings` 등) 사용 시 `HARD FAIL`**. `subtle_paper_sfx.enabled == true` 시 파일 실존 여부·`volume <= 0.40`·`len(trigger_targets) <= 3`만 검증.
   - `mystery_hook` (`kinetic_foley`): `fade_in <= 0.15s`, `amix normalize=0`, SFX 에셋 실존 확인.
   - **V6.2.1 비명화 개방**: `category != "painting"`은 `lyrical_cinema` + `kinetic_foley` 교차 조합을 `HARD FAIL` 없이 정상 통과(`bgm_mood_guard` 및 `album_cover` 원곡 차단은 유지).
3. **Gate 3 (종횡비 3분기 & 엄격 경계 클램핑 검증)**: 모든 디테일 ROI `[0.0, 1.0]` 클램핑, `portrait` Cut 1 풀샷 차단, `max_upscale <= 3.8x`.
4. **Gate 4 (전환 정합성 & 중복 구도 방지 검증)**: 인접/비인접 컷 중복 구도(`IoU > 0.78`, `intentional_callback: true` 제외) 차단, `lyrical_cinema` 시 인물 겹침 크로스페이드 차단.
5. **Gate 5 (자막 안전박스 & 듀얼 타이포 검증)**:
   - `lyrical_cinema` (`cinema_lyric`): **12자 제한 없음**, 실측 렌더링 폭 **`<= 720px`**, 최대 2줄(클라이맥스 3줄 허용), 하단 `<= 1470px`, 폰트 단일 고정(`46~48px`), `min_cut_sec` 가독 체류시간 충족 확인.
   - `mystery_hook` (`impact_54`): `54px` 단일 고정, 한 줄 `<= 12자`(영어 `<= 24자`), 실측 폭 `<= 700px`.
6. **Gate 6 (색상 가독성 & 절제 검증 — V6.2.2)**:
   - `lyrical_cinema`: 본편 최소 2컷 이상 강조 태그 필수(`min_accent_cuts >= 2`, `allow_monochrome_subtitles: true` 예외, 권장 `<= 7컷`), 2색 온도 대비(`#7EC8FF`/`#FF6B63`/`#FFC947`) 및 고명도 배경 그림자 보강 확인.
   - `mystery_hook`: 4축 색충돌 가드 및 풀샷 `7px` 외곽선 확인.
7. **Gate 7 (쇼츠 UI 절대 안전구역 검증)**: 상단(`0~220px`), 우측(`900~1080px` / `impact_54` `890~1080px`), 하단(`1480~1920px`) 침범 0건.
8. **Gate 8 (엔딩 모드 & 명판 순수성 검증)**:
   - `gallery_linger`: `6.0 ~ 10.0s`, 순백/웜화이트, 2~3줄 명판, **`(Public Domain)` 등 법무 괄호 문구 혼입 시 `HARD FAIL`**.
   - `stamp_loop`: `2.5 ~ 3.1s`, 최대 3줄 명판. / `micro_catalog`: `2.5 ~ 3.0s`.
9. **Gate 9 (`story_bible` 핵심 누락 차단 / V5.2 Tier Cap 분기)**:
   - `lyrical_cinema`: **Tier Cap 폐지**. 대신 `story_bible.must_include_details`의 모든 항목이 `cuts[].detail_tag`에 100% 매핑되었는지 `HARD FAIL` 검증.
   - `mystery_hook`/`auto`: 기존 4차원 서사 및 Tier 매트릭스 정합성 검증.
10. **Gate 10 (3개 언어 로컬라이징 & 하이브리드 7단 고정댓글 검증)**: `ko/ja/en` 최소 분량·문단 수($\ge 5$)·금지문자 미혼입 검증.
11. **Gate 11 (제목·테마 프리셋·캐러셀 무결성 검증)**: 호기심/서정 제목 및 4:5 캐러셀 무결성 검증.
12. **Gate 12 (저작권 4중 분리 & 정책 리스크 검증)**: `evidence/` 스냅샷·SHA-256 보존, 8대 정책 리스크 `none`, `album_cover` 원곡 BGM 차단, `audio_licenses.json` 기록 확인.
13. **Gate 13 (도입부 정합성 게이트)**:
    - `lyrical_cinema`: `cut_01 <= 2.2s` 제약 면제, `arc_stage == "illusion_or_setup"` (`3.0 ~ 5.0s`) 허용.
    - `mystery_hook`: `cut_01.duration_sec <= 2.2`, `act == "hook"`, `0.00s hook_sfx` 실존 검증.
14. **Gate 14 (시각 증명 정합성 게이트 — V6.2.1)**:
    - 허용 모드 4종: `macro_proof`, `soft_spotlight`, `pulse_ring`, `outline_trace` (`soft_spotlight`/`pulse_ring`은 `x, y ∈ [0, 1]`, `r ∈ (0, 1]` 검증).
    - `painting` & `lyrical_cinema`: `macro_proof`·`soft_spotlight` 정식 PASS (`pulse_ring`/`outline_trace`는 경고 또는 `allow_vector_on_painting: true`로 허용).
    - **비명화 소재(`category != "painting"`)**: `narrative_mode`와 무관하게 4종 시각 증명 모드 모두 100% PASS.
15. **Gate 15 (총 길이 · 음압 · Safe Zone QA 게이트)**:
    - `lyrical_cinema` (`story_first`): 총 길이 `<= 59.5s`만 하드 제한(30~55s 소프트 권장, 짧은/긴 서사 임의 절단 금지).
    - `mystery_hook`: `viral_short` `[20.0, 27.0]s` / `viral_depth` `[26.0, 33.0]s`.
    - **`qa` 검증**: 실측 음압 `-16.0 LUFS (±1.5 LU)` 및 **`output/debug_safezone_grid.jpg`** 자동 생성.
16. **Gate 16 (V6.2 신설 — 문학성 & Anti-Docent 게이트)**:
    - **동일 종결어미 2회 연속 금지** (예: `~죠` → `~죠` 연속 시 `HARD FAIL`).
    - **메타 평가어 금지** (`걸작`, `명작`, `대작`, `전설`, `위대한`, `놀라운`, `천재적`, `숨겨진 비밀`, `충격적인` 포함 시 `HARD FAIL`).
    - `lyrical_cinema` 모드에서 4단 정서 아크(`arc_stage`) 전 단계(1→2→3→4막) 존재 여부 확인.

---

## 9. `project.json` V6.2 표준 스키마 (`lyrical_cinema` 예시)

```json
{
  "schema_version": "6.2",
  "category": "painting",
  "narrative_mode": "lyrical_cinema",
  "emotional_arc": "arc_reversal_grace",
  "ip_tier": "S",
  "rights_tier": "public_domain",
  "pacing_mode": "story_first",
  "ending_mode": "gallery_linger",
  "series_badge": {
    "enabled": false,
    "text_ko": "",
    "y_px": 235
  },
  "story_bible": {
    "surface_illusion": "비 개인 오후 들판에 나란히 기대앉은 평온한 자매의 휴식",
    "crucial_evidence": "언니의 목에 걸린 'PITY The BLIND' 종이 팻말과 감긴 두 눈",
    "backstory_truth": "앞을 보지 못한 채 아코디언을 연주하며 구걸로 살아가는 빅토리아 시대 소녀들",
    "emotional_core": "눈부신 쌍무지개는 보지 못하지만, 풀잎을 어루만지는 손끝과 햇살의 온기로 세상을 선명히 느끼는 구원",
    "must_include_details": [
      "sisters_peaceful_opening",
      "pity_the_blind_macro",
      "double_rainbow_sky",
      "closed_eyes_irony",
      "hand_touching_grass",
      "butterfly_stillness"
    ]
  },
  "output": {
    "width": 1080, "height": 1920, "fps": 30,
    "font_size": 46,
    "subtitle_preset": "cinema_lyric",
    "caption_box": [180, 1120, 900, 1460],
    "semantic_colors": {"red": "#E04F45", "gold": "#F2C96B", "blue": "#7BB4E3"},
    "max_upscale": 3.8
  },
  "readability_policy": {
    "adaptive_scrim": "off",
    "auto_edge_avoid": false,
    "subtitle_style": {
      "preset": "cinema_lyric",
      "fixed_font_size": 46,
      "max_text_width_px": 720,
      "stroke_width_px": 1.8,
      "text_shadow": "soft_cinema_shadow"
    }
  },
  "audio": {
    "audio_mode": "pure_score",
    "bgm_path": "assets/bgm/lyrical_strings_swell.mp3",
    "bgm_genre_tags": ["chamber_strings", "cinematic_orchestra"],
    "music_sync_markers": {
      "bgm_swell_sec": 18.0,
      "bgm_climax_sec": 34.0,
      "target_climax_cut": "ending"
    },
    "fade_in_sec": 0.5,
    "fade_out_sec": 1.6,
    "target_lufs": -16.0,
    "target_lra": 12.0
  },
  "ending": {
    "mode": "gallery_linger",
    "bg_color": "#F7F5F0",
    "duration_sec": 8.0,
    "zoom_from": 1.02,
    "zoom_to": 1.00,
    "strip_rights_parentheses": true,
    "plaque_lines_ko": [
      "눈먼 소녀 (1856)",
      "존 에버렛 밀레이",
      "버밍엄 미술관 소장"
    ]
  },
  "cuts": [
    {
      "id": "cut_01", "arc_stage": "illusion_or_setup", "detail_tag": "sisters_peaceful_opening",
      "duration_sec": 3.8, "transition": "hard_cut",
      "viewport_spec": {"vw": 0.56, "cx": 0.44, "cy": 0.36, "zoom_to": 1.03},
      "subtitle_y_override": 0.68,
      "subtitle_ko": "비 개인 오후 들판에\n두 소녀가 기대앉아 있다"
    },
    {
      "id": "cut_02", "arc_stage": "reversal", "detail_tag": "pity_the_blind_macro",
      "duration_sec": 4.2, "transition": "hard_cut",
      "viewport_spec": {"vw": 0.24, "cx": 0.46, "cy": 0.49, "zoom_to": 1.04},
      "aha_reveal": {"mode": "macro_proof"},
      "subtitle_y_override": 0.68,
      "subtitle_ko": "목에 걸린 낡은 종이 한 장\n[red]'눈먼 이를 불쌍히 여기소서'[/red]"
    },
    {
      "id": "cut_06", "arc_stage": "grace_or_core", "detail_tag": "hand_touching_grass",
      "duration_sec": 4.4, "transition": "hard_cut",
      "viewport_spec": {"vw": 0.32, "cx": 0.27, "cy": 0.72, "zoom_to": 1.04},
      "subtitle_y_override": 0.68,
      "subtitle_ko": "대신 소녀는 마른 풀잎을 어루만지며\n[gold]세상의 온기[/gold]를 만지고 있었다"
    }
  ],
  "publish": {
    "pinned_comment_mode": "hybrid_literary_cta",
    "pinned_comment_cta_ko": "눈을 감고서야 비로소 선명하게 느껴졌던 순간이 있다면 댓글로 들려주세요."
  }
}
```

---

## 10. 최종 보고 규격

렌더링 완료 후 아래 항목을 간결하게 보고한다.
1. **카테고리, 적용 엔진(`lyrical_cinema` / `mystery_hook`), `emotional_arc`, `story_bible` 핵심 디테일 100% 반영 여부 및 4중 권리 분리 근거**
2. **원본/4K 전처리 해상도, `theme_preset`, 오디오 모드(`pure_score` 무드 가드·클라이맥스 싱크 / `kinetic_foley`), 엔딩 모드(`gallery_linger` / `stamp_loop`)**
3. **V6.2 기술 QA & 문학성(Gate 16) 실측 결과**: 해상도·총 길이, 타이포 프리셋(`cinema_lyric` `<= 720px` / `impact_54` `<= 700px`), 모바일 상·우·하단 UI 침범 0건(`debug_safezone_grid.jpg` 육안 확인), `ambient_blur_bg` 레터박스 0px, 어미 반복·메타 평가어 0건, 명판 권리 괄호 제거 여부, `-16.0 LUFS` 통과 여부
4. **산출 파일 경로(`E:\유튜브 쇼츠\완성본\{project}\{lang}\`) 및 즉시 복사 가능한 제목(`title_{lang}.txt`)·설명란·고정댓글** (유튜브 금지 문자 `< > 《 》` 0건)
5. **2단계 후속 제안 (필수)**: `1단계(ko)` 완료 보고 끝에 반드시 *"이 작품으로 Cut 1 구도·컷 순서·BGM을 다르게 변주한 영어(`en`)·일본어(`ja`) 채널 분리형 버전도 생성해 드릴까요? (작품이 모이면 16:9 4K 컬렉션 합본 롱폼 제작도 가능합니다.)"*라고 질문한다.
6. **3단계 후속 제안 (필수)**: `2단계(en/ja)` 완료 보고 끝에 반드시 *"한국어(`ko`)·영어(`en`)·일본어(`ja`) 각 언어별로 기존 MP4와 4:5 크롭 구도·커버 훅·중간 카드 순서를 다르게 변주한 컴팩트형 4:5 캐러셀도 생성해 드릴까요?"*라고 질문한다.