# 렌더링 운영

## 실행 환경

Python 3.10 이상, Pillow, fontTools, FFmpeg/ffprobe, 한글 글리프를 포함한 TTF/OTF/TTC가 필요하다.
`pipeline.py doctor`로 먼저 확인하라. 빠진 Python 패키지는 작업용 가상환경에
`python -m pip install -r "$ART_SHORTS_SKILL/requirements.txt"`로 설치하고 FFmpeg는 공식 배포처 또는
운영체제의 통상 패키지 관리자를 사용하라. 네트워크/설치 권한 제한을 우회하지 마라.
시스템에 이미 있는 라이브러리를 우선하고 별도 모델/API·GPU·얼굴 인식 패키지를 설치하지 마라.

Linux는 `fc-list :lang=ko file family`로 글꼴을 확인할 수 있다. macOS/Windows는
실제 사용 가능한 글꼴 경로를 지정하라. 특정 Linux 경로를 다른 환경에 복사하지 마라.
TTC에서는 한글을 포함한 적합한 face를 선택하고 누락된 문자는 오류로 처리한다.
글꼴 파일 재배포는 별도의 라이선스 조건이다.

## 다른 컴퓨터에서 사용

ZIP의 `artwork-shorts/` 전체를 함께 이동하라. `SKILL.md`만 복사하면 스크립트와
템플릿을 찾지 못한다. 설치 대상이 스킬 ZIP 가져오기를 지원하면 ZIP을 사용하고,
폴더를 읽는 환경에서는 해당 환경의 스킬 위치에 전체 폴더를 두어라. 스크립트의
실행 경로는 현재 파일 위치에서 계산하므로 원래 컴퓨터의 경로가 필요하지 않다.

별도 작업 폴더에서 가상환경을 만들고 활성화한 후 아래 명령을 실행하라.
`ART_SHORTS_SKILL`에는 압축을 푼 실제 폴더 경로를 넣어라. FFmpeg와 ffprobe는
그 컴퓨터의 PATH에서 실행 가능해야 하며 Python 패키지 설치로 함께 설치되지 않는다.

macOS / Linux (bash):

```bash
ART_SHORTS_SKILL="/absolute/path/artwork-shorts"
python3 -m pip install -r "$ART_SHORTS_SKILL/requirements.txt"
python3 "$ART_SHORTS_SKILL/scripts/pipeline.py" doctor
```

Windows (PowerShell):

```powershell
$ART_SHORTS_SKILL = "C:\path\artwork-shorts"
python -m pip install -r "$ART_SHORTS_SKILL\requirements.txt"
python "$ART_SHORTS_SKILL\scripts\pipeline.py" doctor
```

프로젝트의 이미지·음원·증거 경로는 `project.json` 기준 상대경로로 유지하라.
`output.font_path`는 대상 컴퓨터의 실제 한글 글꼴로 지정하라. 글꼴·코드·자산이
바뀌면 계획 해시도 바뀌므로 `plan`과 시안 검토를 다시 수행하라. ZIP에는 스킬
코드·템플릿·지침·의존성 목록이 들어가며 Python·FFmpeg 실행 파일, 글꼴,
작품 이미지·BGM은 포함하지 않는다. 새 작품 제작에는 자료 검색·다운로드를
위한 인터넷 접속이 필요하다.

## 처리 방식

Pillow로 EXIF 회전·ICC 색상 처리를 적용한 원본을 읽고 각 고정 컷의 화면과
자막을 한 번 합성해 재사용한다. 프레임을 FFmpeg에 직접 전달하여 수천 장의
PNG를 만들지 않는다. 자막은 1080 기준으로 한 번 측정·줄바꿈 후 레이어를
재사용해 시안·미리보기·SRT·최종본을 일치시킨다.

모든 컷에서 크롭 좌표가 고정되며 확대·축소·패닝을 보간하지 않는다. 마지막
컷은 처음부터 전체 contain 화면이고 끝까지 정지한다. 기본 전환은 하드 컷이다.
자막은 흰 글자·4px 검정 외곽선과 부드러운 어두운 그림자(1080 기준 오프셋
3/5px, 흐림 4px)를 적용하여 영상 프레임에 직접 새긴다. 큰 반투명 배경 상자는
사용하지 않는다. 글자의 굵기는 지정된 글꼴이 결정하므로 굵은 한글 글꼴을 우선하라.

360×640 미리보기와 1080×1920 최종본은 같은 타임라인을 사용한다. 인코딩은
H.264/yuv420p·AAC48kHz·faststart이며 음량은 두 번 분석·적용하는 loudnorm,
게인, 페이드 순이다. 처리 스레드는 두 개 수준으로 제한한다.
공식 도구 설명: [FFmpeg 문서](https://ffmpeg.org/documentation.html),
[Pillow 문서](https://pillow.readthedocs.io/en/stable/).

## 출력 파일

| 위치 | 내용 |
|---|---|
| `output/final.mp4` | 1080×1920 영상, 고정 컷, 새겨진 자막, BGM |
| `output/captions.srt` | 같은 타이밍과 줄바꿈의 편집용 자막, 스타일 정보 없음 |
| `output/thumbnail.jpg` | 첫 합성 화면의 1080×1920 JPEG, 크롭과 자막 포함 |
| `output/render.json` | 영상·썸네일 해시와 크기, 계획 해시, 자막 스타일, 인코딩 기록 |
| `plan/storyboard.jpg` | 각 컷의 시작·중간·끝과 자막을 확인하는 시안 |
| `plan/thumbnail.jpg` | 최종 썸네일과 같은 첫 화면 구성의 검토 이미지 |

`--preview`는 `preview.mp4`와 `preview-thumbnail.jpg`(360×640)를 만든다.
`plan --draft`의 검토 이미지에는 미승인 표시가 붙는다. 실제 최종 썸네일은
승인된 계획으로 최종 렌더할 때 출력 폴더에 새로 만든다. 썸네일을 계획 폴더에서
임의로 복사하여 누락을 감추지 마라. QA는 출력 썸네일의 형식·해상도·해시를
검사하고 배포 패키지에도 같은 파일을 넣는다.

## 오류별 조치

| 오류 | 조치 |
|---|---|
| rights/policy/editorial pending | 실제 조사·원본 검토를 완료하거나 다른 자산 선택 |
| stale storyboard hash | 변경된 내용으로 `plan` 재실행, 시안 열람 후 정확한 해시 기록 |
| 부족한 원본 해상도 | 구역을 넓히거나 더 큰 합법적 원본 확보 |
| caption overflow / missing glyphs | 문장을 줄이거나 적절한 한글 글꼴 선택 |
| music too short | 긴 트랙 선택 또는 명시적으로 반복 결정 후 이음새 청취 |
| 영상이 이미 존재 | 새 출력 폴더 사용 또는 의도한 재렌더에만 `--force` 사용 |
| ffmpeg failure | `render-error.log`의 관련 끝부분만 읽고 실제 원인을 수정 |
| QA provenance mismatch | 해당 파일을 만든 `render.json`과 현재 계획 해시를 비교 |
| Camera motion is disabled | 이전 타임라인을 재사용하지 말고 고정 `crop_scale`로 `plan` 재실행 |
| thumbnail missing / hash mismatch | 현재 계획으로 최종 렌더를 다시 수행하고 영상과 함께 QA |

미리보기는 `preview/`, 최종본은 `output/`으로 분리하는 것을 기본으로 하라.
미리보기와 최종본을 같은 폴더에 순서대로 만들 수도 있지만 `render.json`은 그
폴더에서 마지막으로 수행한 렌더의 기록이다. 최종본 이후 추가 미리보기가
필요하면 별도 폴더에 저장해 최종 기록을 보존하라. `qa`는 1080 최종본용이다.
영상 바이트나 로그 전체를 대화에 넣지 말고 요약·경로·해시·오류만 전달하라.
테스트용 내부 인코딩 함수가 있어도 실제 제작에서는 항상 검증된 CLI를 사용하라.
