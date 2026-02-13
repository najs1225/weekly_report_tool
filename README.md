# 주간업무보고 자동화 도구

Git 커밋 로그(월~금)를 수집해 프로젝트별로 요약하고, 기존 Word 양식(DOCX)에 맞춰 주간업무보고를 생성함.

처음 쓰는 사람용 상세 가이드: `GETTING_STARTED_KR.md`

## 주요 기능

- 월요일 00:00 ~ 금요일 23:59:59 커밋만 수집
- 작성자 필터(이름/이메일) 기반으로 내 커밋만 집계
- `[완료]`, `[진행중]`, `[진행중-xx%]` 상태 표기
- 템플릿 글머리/폰트/문단 스타일 유지
- 금주 커밋 없는 프로젝트 자동 생략
- `--init`, `--check-config`로 초기 설정 자동화

## 빠른 시작

### 1) 설치

WSL/Linux:

```bash
cd /path/to/weekly_report_tool
bash scripts/setup.sh
```

Windows PowerShell:

```powershell
cd C:\path\to\weekly_report_tool
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

### 2) 설정 파일 생성

```bash
python3 run_weekly_report.py --init --config config.yaml
```

- `--init`은 `config.example.yaml` 기반으로 `config.yaml`을 생성함.
- TTY 환경에서는 팀명/이름/작성자 필터 등을 질문해서 채워줌.
- SourceTree 북마크가 있으면 레포 자동 가져오기 가능.

### 3) 설정 검증

```bash
python3 run_weekly_report.py --check-config --config config.yaml
```

- 템플릿 경로, 표 인덱스/셀 위치, 레포 경로, Git 저장소 여부를 검사함.

### 4) 보고서 생성

```bash
python3 run_weekly_report.py --config config.yaml
```

기준일 지정:

```bash
python3 run_weekly_report.py --config config.yaml --as-of 2026-02-13
```

미리보기(JSON):

```bash
python3 run_weekly_report.py --config config.yaml --dry-run
```

## 설정 핵심 항목

- `report.template_path`: 기준 Word 템플릿 경로
- `report.output_dir`: 생성 파일 저장 폴더
- `report.output_name_pattern`: 예) `주간 업무 보고_홍길동_{date}.docx`
- `report.owner_tag`: `-` 항목 끝에 붙는 이름 태그 (예: `(홍길동)`)
- `collect.authors.names/emails`: 수집할 커밋 작성자 필터
- `projects[*].repos[*].path`: 각 Git 레포 절대 경로

프로젝트/레포 추가 예시:

```yaml
projects:
  - name: "제품A / 백엔드"
    repos:
      - name: "service-a"
        path: "/absolute/path/to/service-a"
```

## 보고서 스타일 규칙

- 프로젝트 이름에 `/`가 있으면 대제목/중제목으로 분리 출력
- 같은 대제목이 연속되면 대제목은 한 번만 출력
- `i.` 레벨은 공란 유지, 실제 커밋은 `-` 레벨에만 출력
- `-` 항목 끝에는 `report.owner_tag` 값 자동 추가

## Jenkins 예시

현재 샘플 크론: 매주 목요일 17:00 (`0 17 * * 4`)

```bash
set -euo pipefail
cd /mnt/d/0.주간업무보고/weekly_report_tool
pip3 install --user -r requirements.txt
python3 run_weekly_report.py --check-config --config config.yaml
python3 run_weekly_report.py --config config.yaml
```

## GitHub 공유 시 권장

- 커밋 대상: `config.example.yaml`, `src/`, `scripts/`, `README.md`
- 커밋 제외: `config.yaml`, 생성된 `.docx`, `.venv/`
- 이 저장소는 `.gitignore`에 위 항목이 포함되어 있음
