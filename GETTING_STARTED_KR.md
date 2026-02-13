# 주간업무보고 도구 - 처음부터 끝까지

이 문서는 처음 받는 사람이 바로 실행할 수 있게 순서대로 정리한 가이드임.

## 0) 준비물

- Python 3.10+
- Git
- (권장) Windows 사용자는 WSL Ubuntu
- 커밋 로그를 읽을 로컬 Git 레포들
- 보고서 템플릿 DOCX 1개

## 1) 저장소 받기

```bash
git clone <REPO_URL>
cd weekly_report_tool
```

## 2) 의존성 설치

Linux/WSL:

```bash
bash scripts/setup.sh
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

## 3) 내 설정 파일 생성

```bash
python3 run_weekly_report.py --init --config config.yaml
```

- `config.example.yaml`을 기반으로 `config.yaml` 생성
- 대화형 환경에서는 팀명/성명/작성자 필터를 질문받아 자동 입력
- SourceTree 북마크가 있으면 레포 경로 자동 가져오기 가능

## 4) 설정 항목 직접 확인

`config.yaml`에서 최소 아래 4가지는 확인 필요:

1. `report.template_path` : 기준 템플릿 `.docx` 경로
2. `report.output_dir` : 생성 파일 저장 폴더
3. `report.owner_tag` : `-` 항목 끝에 붙일 이름 태그 (예: `(홍길동)`)
4. `collect.authors` : 내 커밋만 집계할 이름/이메일
5. `projects[*].repos[*].path` : 실제 로컬 Git 레포 경로

## 5) 설정 유효성 검사

```bash
python3 run_weekly_report.py --check-config --config config.yaml
```

정상이라면 `CONFIG_CHECK_OK` 출력.

## 6) 미리보기 실행(문서 미생성)

```bash
python3 run_weekly_report.py --config config.yaml --dry-run
```

JSON으로 어떤 항목이 들어갈지 먼저 확인 가능.

## 7) 실제 보고서 생성

```bash
python3 run_weekly_report.py --config config.yaml
```

특정 주차로 생성하려면:

```bash
python3 run_weekly_report.py --config config.yaml --as-of 2026-02-13
```

## 8) Jenkins 등록 (선택)

샘플 크론: 매주 목요일 17:00

```text
0 17 * * 4
```

스크립트 예시:

```bash
set -euo pipefail
cd /path/to/weekly_report_tool
pip3 install --user -r requirements.txt
python3 run_weekly_report.py --check-config --config config.yaml
python3 run_weekly_report.py --config config.yaml
```

## 9) 공유 시 주의

- `config.yaml`은 개인 정보/로컬 경로가 있으므로 공유 금지
- 생성된 `.docx`도 저장소 커밋 금지
- 저장소에는 `config.example.yaml`만 포함

## 10) 자주 발생하는 오류

1. `Permission denied` (DOCX 파일 잠김)
   - 원인: 생성 대상 파일을 Word에서 열어둠
   - 조치: 파일 닫고 재실행

2. `REPO_PATH_MISSING`
   - 원인: config 경로 오타
   - 조치: `projects[*].repos[*].path` 실제 경로로 수정

3. `TEMPLATE_NOT_FOUND`
   - 원인: 템플릿 경로 오타
   - 조치: `report.template_path` 수정
