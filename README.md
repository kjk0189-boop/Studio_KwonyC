# Studio KWONYC

개인 게임과 개발 이력을 모으는 스튜디오 홈페이지 프로젝트입니다.

**새 노트북·새 채팅:** [작업 인수인계](HANDOFF.md) → [설치·실행 안내](docs/SETUP.md) → [이번 인계 검증 기록](docs/HANDOFF-VERIFICATION.md)을 먼저 읽습니다. Git·Node.js로 기본 개발이 가능하며 필수 환경변수·별도 패키지 설치·빌드 단계는 없습니다.

![Studio KWONYC 남색·흰색 로고](assets/branding/studio-kwonyc-variants-preview.png)

- 홈페이지 주소: **https://studiokwonyc.com/** — Oracle VM 배포·외부 HTTPS 검증 완료
- 대표 게임: [하루 스도쿠](https://kjk0189-boop.github.io/haru-sudoku/) — 기존 GitHub Pages 배포
- 신규 게임은 [겹겹의 방](https://kjk0189-boop.github.io/folded-rooms/)이며 홈과 작업에서 플레이 링크로 소개합니다.
- [LLM 위키](wiki/README.md) · [진행 체크리스트](wiki/checklist.md) · [디자인 방향과 참고 사이트](wiki/homepage-design.md)
- [로고 다운로드·Illustrator 편집 안내](assets/branding/README.md)

## 현재 상태

Oracle Osaka VM에 Ubuntu와 Caddy를 준비하고 가비아 도메인·DNS·HTTPS를 연결했습니다. **site/의 홈페이지를 실제 도메인에 배포했습니다.** 외부 HTTPS 200·HTTP/www 이동·이미지/폰트 응답과 HTML SHA-256 일치를 확인했습니다. 이후 수정은 [배포·복구 안내](wiki/deployment.md)를 따릅니다. Git push만으로 자동 배포되지는 않습니다.

다음은 **모바일·태블릿·데스크톱에 맞춰 재배치되는 깔끔한 포트폴리오** 제작입니다. 게임·개발 프로젝트·이력·개발 기록을 담습니다. 승인된 로고는 STUDIO 위 / KWONYC 아래 구성을 사용합니다.

레퍼런스는 사용자가 선택한 [백성준 포트폴리오](https://baekseongjun.github.io/)와 [Studio.Design](https://studio.design/)입니다. 실제 이력은 추가 정보를 받은 뒤 작성합니다. 정적 검사와 로컬 콘텐츠 표시를 확인했으나 모바일 화면별 시각 검증은 브라우저 자동 제어 중단으로 미완료입니다.

## 홈페이지 미리보기

프로젝트 폴더의 내 PC 터미널에서 실행하고 표시된 주소를 엽니다. 별도 패키지 설치는 필요 없습니다.

```sh
node scripts/serve-site.mjs
```

주소: http://127.0.0.1:4173/ · 종료: Ctrl+C · [구현·검증 안내](wiki/website-implementation.md)

## 폴더

| 경로 | 내용 |
|---|---|
| `wiki/` | 최신 사실, 결정, 작업 절차, 누적 작업 일지 |
| `site/` | 정적 홈페이지 소스와 실제 웹 배포용 자산 |
| `assets/branding/` | 승인된 PNG 시안과 남색·흰색 SVG·PNG·PDF·EPS |
| `scripts/` | 로고 내보내기와 저장소 검증 도구 |
| `AGENTS.md` | 협업과 기록 지침 |

## 작업을 이어갈 때

`AGENTS.md` → `HANDOFF.md` → `docs/SETUP.md` → `wiki/README.md` 순서로 읽고 Git 상태를 확인합니다. 과거 시행착오 문서보다 최신 인수인계를 우선합니다. 의미 있는 작업 완료 시 HANDOFF.md·관련 위키·작업 일지를 갱신하고 커밋·push 여부를 정확히 기록합니다.

이 기록은 전체 채팅 원문이나 VM 전체 백업이 아닙니다. 스도쿠 코드는 [별도 게임 저장소](https://github.com/kjk0189-boop/haru-sudoku)에서 관리합니다. 개인 키·토큰·결제 상세는 포함하지 않습니다.

## 로고 재생성·검증

```sh
python -m pip install -r requirements-branding.txt
python scripts/export_branding.py
python scripts/validate_repository.py
node scripts/check-site.mjs
node scripts/site-graph.mjs
```

로고 내보내기는 승인 PNG에서 글자 외곽을 추출합니다. 원본의 질감은 PNG로 보관하고 벡터에서는 작은 얼룩을 정리합니다. 네이티브 `.ai`는 아직 없으며 SVG 또는 PDF를 Illustrator로 열어 AI로 저장할 수 있습니다. Illustrator 실열기 검증은 미실행입니다.
