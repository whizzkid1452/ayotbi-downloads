# 어엿비 macOS 베타 다운로드

설치 파일은 [GitHub 릴리스](https://github.com/whizzkid1452/ayotbi-downloads/releases)에서 받습니다. 이 베타는 Apple Silicon과 macOS 14 이상을 지원합니다.

## 자동 배포와 업데이트

[어엿비 소스 저장소](https://github.com/whizzkid1452/Ayotbi)의 `main`에서 CMake 버전이 올라가면 이 저장소의 GitHub Actions가 다음 검사 때 해당 커밋을 빌드합니다. 예약 검사는 매일 오전 2시 17분(한국시간)에 한 번 예약되며, Actions에서 `macOS beta release`를 수동 실행할 수도 있습니다. 수동 실행의 `verify_only` 기본값은 현재 공개판과 서명키의 검증만 실행합니다.

헤드리스 테스트와 macOS 시작 검사를 통과한 DMG는 릴리스 초안에 보관합니다. 별도 게시 작업이 기존 Sparkle 공개키로 서명을 검증하고, 공개 다운로드의 체크섬이 일치한 뒤 [업데이트 피드](https://raw.githubusercontent.com/whizzkid1452/ayotbi-downloads/main/macos/beta/appcast.xml)를 갱신합니다. 게시 작업은 `macos-beta` 환경의 암호화된 `SPARKLE_EDDSA_KEY`를 사용합니다. 일반 빌드에는 이 키가 전달되지 않습니다.

공개 저장소의 표준 GitHub 러너와 릴리스 첨부 파일을 사용합니다. 이 베타의 DMG에는 임시 코드 서명이 적용되며 macOS의 첫 실행 확인이 필요할 수 있습니다.
