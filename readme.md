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
