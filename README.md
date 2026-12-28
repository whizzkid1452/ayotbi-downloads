# 어엿비 macOS 베타 다운로드

설치 파일은 [GitHub 릴리스](https://github.com/whizzkid1452/ayotbi-downloads/releases)에서 받습니다. 이 베타는 Apple Silicon과 macOS 14 이상을 지원합니다.

## 자동 배포와 업데이트

예약 검사는 매일 오전 2시 17분(한국시간)에 한 번 읽기 전용으로 실행합니다. 새 버전의 빌드·게시가 필요하면 Actions에서 `macOS beta release`를 수동 실행하고 `verify_only`를 해제합니다. 릴리스 초안, 게시 및 업데이트 피드 쓰기는 한국시간 22:00~01:55(종료 시각 제외) 사이에서만 허용되며, 02:00 전 작업 마무리를 위해 마지막 5분은 비워 둡니다. 수동 실행의 `verify_only` 기본값은 현재 공개판과 서명키의 검증만 실행합니다.

헤드리스 테스트와 macOS 시작 검사를 통과한 DMG는 릴리스 초안에 보관합니다. 별도 게시 작업이 기존 Sparkle 공개키로 서명을 검증하고, 공개 다운로드의 체크섬이 일치한 뒤 [업데이트 피드](https://raw.githubusercontent.com/whizzkid1452/ayotbi-downloads/main/macos/beta/appcast.xml)를 갱신합니다. 게시 작업은 `macos-beta` 환경의 암호화된 `SPARKLE_EDDSA_KEY`를 사용합니다. 일반 빌드에는 이 키가 전달되지 않습니다.

공개 저장소의 표준 GitHub 러너와 릴리스 첨부 파일을 사용합니다. 이 베타의 DMG에는 임시 코드 서명이 적용되며 macOS의 첫 실행 확인이 필요할 수 있습니다.
