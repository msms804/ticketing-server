---
description: 현재 변경을 보고 브랜치명·커밋 메시지·PR description을 추천 (커밋은 하지 않음)
---

현재 작업 트리의 변경사항을 분석해서 커밋 준비를 도와라.

## 반드시 지킬 것
- **직접 커밋/푸시/브랜치 생성을 하지 마라.** 사용자가 직접 커밋한다.
  `git add`, `git commit`, `git push`, `git checkout -b` 등 상태를 바꾸는 명령을 실행하지 말 것.
- 읽기 전용 git 명령(`git status`, `git diff`, `git log`, `git remote -v`)만 사용해 현황을 파악하라.

## 절차
1. `git status`와 `git diff`(스테이징 안 된 것 + 스테이징된 것), 필요하면 `git log --oneline -5`로
   현재 브랜치·원격·이번 변경 내용을 파악한다.
2. 아래 3가지를 추천한다.

## 출력 형식

### 브랜치 이름
- 변경 성격에 맞는 이름 1개 (예: `feat/...`, `fix/...`, `refactor/...`, `chore/...`).
- 이미 feature 브랜치 위이고 그대로 쓰면 되면 "현재 브랜치 유지"라고 말한다.
- 사용자가 실행할 명령을 코드블록으로 제시(실행은 하지 말 것): `git checkout -b <이름>`

### 커밋 메시지
- Conventional Commits 접두사(`feat`, `fix`, `refactor`, `chore`, `docs`, `test`) + 한국어 요약 한 줄.
- 변경이 여러 개면 본문에 불릿으로 핵심을 정리.
- 코드블록으로 복사 가능하게 제시.

### GitHub PR description
- Markdown으로: `## 개요`, `## 포함 내용`, 필요시 `## 실행` / `## 검증` / `## 다음 단계`.
- 코드블록으로 복사 가능하게 제시.

## 컨벤션
- 이모지를 쓰지 않는다(코드·메시지·설명 전부). CLAUDE.md 규칙을 따른다.
- 커밋 메시지에 `Co-Authored-By`나 Claude/Anthropic 기여 표시(트레일러, "Generated with" 등)를
  넣지 않는다. 순수하게 변경 내용만 담는다.
