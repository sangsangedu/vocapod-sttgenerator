# vocapod 서버 번들

## 1. 요구사항
- 옵션 A: Docker 설치(권장)
- 옵션 B: Python 3.11 + ffmpeg 설치
- 위 옵션 모두 설치된 패키지입니다.
## 2. 환경변수 .env 셋업
`.env.example`를 `.env`로 복사 후 값 수정:
- `SECRET_KEY`: 운영용 랜덤 문자열로 교체
- `CORS_ORIGINS`: 접근을 허용할 웹 도메인/아이피
- `PORT`: 기본 5000

## 3-A. Docker로 실행(권장)


Docker와 Docker Compose.yml이 있는지 확인합니다.(이미 포함되어있음)
프로젝트 루트(즉, docker-compose.yml 파일이 있는 폴더)에서 터미널을 엽니다.
아래 명령어를 실행하여 컨테이너를 빌드하고 실행합니다:

docker-compose up --build

처음 실행 시 이미지를 빌드하고, 이후에는 변경 사항이 있을 때만 다시 빌드됩니다.
백그라운드(Detached) 모드로 실행하려면 -d 옵션을 추가하세요:

docker-compose up -d --build

실행이 완료되면, 터미널에 출력되는 로그에서 서버가 어떤 포트로 열렸는지 확인할 수 있습니다(보통 docker-compose.yml의 ports 설정 참고).

웹 브라우저에서 해당 포트로 접속해 서버가 정상적으로 동작하는지 확인하세요.

추가로, 서버를 중지하려면 아래 명령어를 사용합니다:

docker-compose down

도커 실행 중 문제가 발생하거나, 추가적인 설정이 필요하다면 알려주세요.

// 포트는 8001~8004 nginx, 이미지 가상환경으로 할 예정. 내일 서버 설정 되는대로 전달받고 바로 적용하기