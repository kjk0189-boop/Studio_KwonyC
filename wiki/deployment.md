# 도메인 홈페이지 배포와 이후 수정

## 2026-12-30 / 겹겹의 방 카드 미리보기 수정 배포

운영 정적 릴리스는 `20261230T001539Z-8a6e768`다. 되돌릴 운영본은 `20261230T000112Z-bd626c2`다.
직전 운영본을 복제한 뒤 홈과 작업의 HTML 및 디자인 CSS를 적용하고 `current` 링크를 전환했다. 서버 내부 HTTPS에서 홈, 작업, 디자인 CSS, 카드 이미지의 해시를 릴리스 파일과 대조했다.
공개 HTTPS에서 홈과 작업의 새 CSS 버전을 확인했다. Chrome에서 두 페이지를 각각 10가지 너비로 확인했고, 블로그와 차추천도 HTTP 200을 응답했다. [홈의 게임 카드](https://studiokwonyc.com/#folded-rooms)

## 2026-12-30 / 겹겹의 방 홈페이지 배포

서버 정상화 후 bd626c2의 정적 파일 6개를 운영에 적용했다. 당시 활성 릴리스는 20261230T000112Z-bd626c2이고 이전 릴리스는 20261208T014016Z-c5ebb53다.
직전 운영본을 새 릴리스에 복제하고 겹겹의 방 카드 변경 파일을 적용했다. Caddy가 정적 사이트를 제공하는 current 링크를 새 릴리스로 전환한 뒤 내부 HTTPS의 홈·작업·이미지 응답으로 파일 해시를 대조했다.
문제가 발생하면 위 이전 릴리스가 정적 파일 복구 기준이다. 외부 HTTPS에서 홈·작업·소개와 카드 이미지·디자인 파일을 배포본과 대조했다. 블로그와 차추천은 HTTP 200을 응답했다. 브라우저에서 작업의 플레이 버튼으로 게임판과 14개 스테이지 표시를 확인했다. [홈페이지 게임 카드](https://studiokwonyc.com/work/#folded-rooms)

기준일: 2026-10-28. **실제 Oracle VM 배포·외부 HTTPS 검증 완료.**

## 지금 접속할 주소

- https://studiokwonyc.com/ — 홈페이지 HTTP 200
- https://www.studiokwonyc.com/ — 루트 HTTPS로 HTTP 301 이동
- http://studiokwonyc.com/ — HTTPS로 HTTP 308 이동

가비아 도메인·DNS 연결은 이미 완료돼 이번에는 DNS를 변경하지 않았다. 도메인 재구매·VM 재생성·별도 호스팅 구매도 하지 않았다.

## 이번에 실제 진행한 순서

1. 기존 SSH 키로 서버를 읽기 전용 확인: Caddy active, 기존 root /usr/share/caddy, 디스크 여유 42G.
2. site/만 tar.gz로 패키징. 위키·Git·개인 키·로컬 환경은 포함하지 않음.
3. 기존 SSH/SCP로 서버 사용자 전용 임시 보관 폴더에 전송하고 SHA-256 확인.
4. /srv/studio-kwonyc/releases 아래 새 릴리스 폴더로 풀고 Caddy 읽기 권한 확인.
5. 새 Caddy 설정 validate → 기존 설정 백업 → current 심볼릭 링크 전환 → Caddy reload.
6. 서버 내부 HTTPS 응답의 HTML SHA-256과 릴리스 파일을 비교.
7. 외부 HTTPS·www·HTTP 이동 및 이미지·폰트 응답 확인. 외부 HTML도 로컬 파일 SHA-256과 일치.

## 배포 기록

| 항목 | 값 |
|---|---|
| 최초 릴리스 | 20261028T073458Z-7a65d36 |
| 사이트 소스 커밋 | 7a65d36 |
| 실제 파일 | /srv/studio-kwonyc/releases/20261028T073458Z-7a65d36 |
| Caddy 제공 경로 | /srv/studio-kwonyc/current |
| 이전 설정 백업 | /etc/caddy/Caddyfile.before-20261028T073458Z-7a65d36 |
| 업로드 보관 | /home/ubuntu/.studio-kwonyc-deploy |
| 아카이브 SHA-256 | 5a5a553415164f0ddd0204aa1e54e473b7edcb70aba8742af1905b0eb17b5ce6 |

초기 배포 이전에는 릴리스 폴더가 없었다. 기존 /usr/share/caddy 파일은 변경하지 않았으며 설정 백업으로 기본 페이지 복귀가 가능하다.

## 이후 수정 방법

**언제든 수정·재배포 가능하다.** 도메인은 유지하고 새 정적 파일을 올린다.

1. 내 PC에서 site/index.html, site/design.css, site/styles.css 등을 수정.
2. 내 PC PowerShell의 이 프로젝트 폴더에서 node scripts/serve-site.mjs 실행 → 로컬 화면 확인. 이미 실행 중이면 브라우저 새로고침.
3. node scripts/check-site.mjs와 관련 검사, 위키 갱신 후 Git 커밋·push.
4. **내 PC PowerShell**에서 아래 배포 스크립트 실행. Ubuntu SSH 창에서 실행하는 명령이 아니다.

```powershell
.\scripts\deploy-site.ps1 -PrivateKey "$env:USERPROFILE\Desktop\코덱스\ssh-key-2026-10-28.key"
```

개인 키가 다른 곳에 있으면 PrivateKey 경로만 실제 보관 위치로 바꾼다. 키 내용은 공유하거나 저장소에 올리지 않는다. 미커밋 site 변경이 있으면 스크립트가 중단하므로 먼저 커밋한다. 기존 SSH 신뢰 등록과 키 접근 권한이 필요하다.

5. https://studiokwonyc.com/ 에서 최신 내용·이미지·폰트·모바일을 확인. 이전 화면이면 Ctrl+F5로 새로고침.

GitHub push만으로 Oracle VM에 자동 배포되는 구성은 아니다. 현재는 이 스크립트를 실행해야 서버가 갱신된다. 게임은 기존 GitHub Pages 배포를 유지하며 홈페이지 배포가 게임 코드를 변경하지 않는다.

## 되돌리기

스크립트는 적용 중 reload·서버 내부 확인이 실패하면 이전 Caddy 설정과 current 링크를 복원하도록 작성했다. **성공 경로는 실제 실행했지만 실패를 강제로 발생시키는 복구 실험은 하지 않았다.**

첫 배포 이전 기본 페이지로 되돌려야 할 때만 **Ubuntu SSH 터미널**에서 다음을 실행한다.

```bash
sudo cp -p /etc/caddy/Caddyfile.before-20261028T073458Z-7a65d36 /etc/caddy/Caddyfile
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
```

validate 성공 후 sudo systemctl reload caddy. 이후 일반 업데이트의 이전 버전 복귀는 보관된 릴리스와 해당 Caddy 백업을 함께 확인하고 진행한다. 릴리스·업로드 파일 자동 삭제와 정기 백업은 아직 구성하지 않았다.

## 검증 범위

- PowerShell 배포 스크립트 문법 검사와 원격 shell 성공 경로 실제 실행.
- Caddy validate·active·reload 및 서버 내부 TLS/HTML 일치.
- 외부 클라이언트의 인증서 검증을 켠 HTTPS 성공. 인증서 상세 만료일·향후 갱신 실험과 구분.
- 실제 도메인의 design.css, 게임 이미지, Pretendard WOFF2, Poppins TTF HTTP 200·정상 Content-Type.
- 모바일 시각·터치·200% 확대는 이전 브라우저 자동 제어 오류로 미완료. 외부 HTTP 검증을 UI 검증으로 간주하지 않는다.
- 운영 무료 한도·MFA·예약 IP·SSH 소스 제한 등은 기존 [체크리스트](checklist.md)의 별도 항목이다.

공식 근거: [Caddy root와 /srv 권장](https://caddyserver.com/docs/caddyfile/directives/root), [validate·reload](https://caddyserver.com/docs/command-line).

## 사이트 소유 확인

- 홈페이지 HTML의 `<head>`에 네이버 서치어드바이저와 Google Search Console의 소유 확인 메타 태그를 넣었다. 외부 HTTPS에서 기본 도메인과 `www`에서 이동하는 홈페이지의 태그 위치와 값을 확인했다.
- 소유 확인 결과는 두 서비스의 관리 화면에서 사용자가 확인한다. [Studio KWONYC 홈](https://studiokwonyc.com/)

## 사이트맵·robots.txt·RSS

- 사이트맵에는 홈·작업·소개·기록, Blog와 분류, 발행 글의 대표 주소가 들어간다. [사이트맵](https://studiokwonyc.com/sitemap.xml)
- RSS는 최근 공개 글의 제목, 주소, 발행일과 본문을 제공한다. 공개 글의 발행과 공개 내리기가 사이트맵·RSS에 자동 반영된다. [RSS](https://studiokwonyc.com/rss.xml)
- `robots.txt`는 검색 로봇에 사이트맵 위치와 관리자·코딩 경로의 수집 제한을 알려준다. [robots.txt](https://studiokwonyc.com/robots.txt)

### 검색엔진에 제출하기

1. Google Search Console에서 소유 확인한 사이트를 선택한다. **Sitemaps → 새 사이트맵 추가**에서 사이트맵 주소를 입력하고 **제출**한다. 사이트 주소가 미리 표시된 입력란에는 `sitemap.xml`을 넣는다. Google은 루트의 `robots.txt`를 자동으로 읽는다. [Google 사이트맵 도움말](https://support.google.com/webmasters/answer/7451001?hl=ko) · [Google robots.txt 안내](https://developers.google.com/crawling/docs/robots-txt/create-robots-txt?hl=ko)
2. 네이버 서치어드바이저의 **웹마스터 도구**에서 소유 확인한 사이트를 선택한다. **요청 → 사이트맵 제출**에 사이트맵, **요청 → RSS 제출**에 RSS 주소를 입력한다. [네이버 RSS·사이트맵 제출 안내](https://searchadvisor.naver.com/guide/request-feed)
3. 네이버의 **검증 → robots.txt**에서 **수집요청**을 눌러 갱신된 크롤링 설정을 알린다. [네이버 robots.txt 안내](https://searchadvisor.naver.com/guide/seo-basic-robots)

## ㅊㅊㅊ Streamlit 앱 배포

- 2026-12-14에 팀 소스 `ad05569`를 앱 전용 릴리스 `20261214T063621Z-ad05569`로 배포했다. 앱은 배포 시점의 팀 CSV로 차량·판매·FAQ 데이터를 읽는다. [공개 앱](https://studiokwonyc.com/chachacha/)
- `studio-chachacha.service`가 Python 3.13.17과 `uv.lock`에 고정된 환경에서 Streamlit을 실행한다. 자동 시작을 등록했으며 앱 포트는 루프백에 바인딩한다.
- 사이트의 기존 Caddy 가져오기 경로에 `chachacha.caddy`를 추가했다. `/chachacha`는 `/chachacha/`로 308 이동하며 Streamlit에도 같은 경로 접두사를 설정했다. Caddy 설정 검사와 외부 HTTPS의 앱 상태 응답을 확인했다.
- 앱을 갱신할 때는 새 릴리스에 잠긴 의존성을 설치하고 앱 서비스의 실행 경로를 전환한 뒤 내부 상태와 공개 화면을 확인한다. 앱 공개를 되돌릴 때는 해당 Caddy 설정 조각을 가져오기 대상에서 옮기고, 전체 설정 검사 뒤 Caddy를 다시 불러온 후 앱 서비스의 자동 시작과 실행을 내린다.
