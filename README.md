# artwork-shorts V6.2 포터블 설치 가이드 (다른 PC 구동용)

이 ZIP 패키지에는 **artwork-shorts-v6.2** 스킬과 V6.2 듀얼 내러티브 렌더링 엔진(`lyrical_cinema` / `mystery_hook`), 전용 한글 명조 폰트(마루부리·Noto Serif KR), 전처리된 Foley SFX 5종, 검증된 스타터 BGM 8곡이 모두 포함되어 있습니다.

## 1. 사전 필수 프로그램 (다른 PC에 1회 설치)
1. **Python 3.10 이상** (설치 시 `Add python.exe to PATH` 체크)
2. **FFmpeg (`ffmpeg`, `ffprobe`)**
   - Windows (PowerShell): `winget install Gyan.FFmpeg`
   - macOS (Homebrew): `brew install ffmpeg`
   - 설치 후 새 터미널에서 `ffmpeg -version` 및 `ffprobe -version` 정상 출력 확인

## 2. 원클릭 설치 (Windows)
압축을 푼 폴더에서 PowerShell을 열고 아래 명령어를 실행하세요:
```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
```
자동으로 다음 작업이 수행됩니다:
- `artwork-shorts/` 폴더를 `%USERPROFILE%\.agents\skills\artwork-shorts\`로 복사
- `pip install -r requirements.txt` (`Pillow>=10.0`, `fonttools>=4.40`) 설치
- `python`, `ffmpeg`, `ffprobe` 실행 가능 여부 자동 점검

## 3. 수동 설치 (macOS / Linux / Windows)
1. 압축 내 `artwork-shorts` 폴더 전체를 아래 경로로 복사:
   - Windows: `C:\Users\<사용자명>\.agents\skills\artwork-shorts`
   - macOS/Linux: `~/.agents/skills/artwork-shorts`
2. 파이썬 패키지 설치:
   ```bash
   pip install -r artwork-shorts/requirements.txt
   ```

## 4. 경로 및 출력 폴더 참고
- 엔진은 하드코딩된 사용자 경로 없이 상대 경로와 시스템 `ffmpeg`만 사용합니다.
- `render.py`의 기본 완성본 허브(`DEFAULT_EXPORT_HUB`)는 `E:\유튜브 쇼츠\완성본`이지만, 다른 PC에 `E:\` 드라이브가 없으면 자동으로 `<프로젝트 상위폴더>/완성본_MP4_모음/`으로 안전하게 폴백 저장됩니다.
- `artwork-shorts/assets/bgm/`에 포함된 8곡의 스타터 BGM은 신규 프로젝트 생성 시 `<project>/assets/bgm/`으로 복사해 바로 사용할 수 있습니다.

## 5. 기본 실행 명령어 예시
```bash
# 1. 사전 검증 (V6.2 16대 게이트)
python ~/.agents/skills/artwork-shorts/scripts/pipeline.py preflight --project project.json --require-storyboard

# 2. V6.2 서정 시네마 렌더링 (명화·역사사진·타로)
python ~/.agents/skills/artwork-shorts/scripts/render.py --project project.json --out output --lang ko --category painting --narrative-mode lyrical_cinema --pacing-mode story_first --ending-mode gallery_linger --audio-mode pure_score

# 3. 4:5 컴팩트 인스타그램 캐러셀
python ~/.agents/skills/artwork-shorts/scripts/render.py --project project.json --out output --lang ko --carousel-only --carousel-mode compact --carousel-aspect 4:5

# 4. 기술 QA (-16 LUFS & debug_safezone_grid.jpg)
python ~/.agents/skills/artwork-shorts/scripts/pipeline.py qa --project project.json --video output/final_ko.mp4 --out output/qa.json
```
