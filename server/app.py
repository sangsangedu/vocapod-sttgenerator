from flask import Flask, request, jsonify, render_template, session, url_for
from flask_cors import CORS
from gtts import gTTS
from scipy.io import wavfile
import numpy as np
import subprocess
import os
import uuid
import sys
import re
import hashlib
import shutil
import time
import logging


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VENDOR_DIR = os.path.join(BASE_DIR, "vendor")
if os.path.isdir(VENDOR_DIR) and VENDOR_DIR not in sys.path:
    sys.path.insert(0, VENDOR_DIR)

import shutil

def resolve_ffmpeg_bin():
    # 1) 환경변수
    p = os.environ.get("FFMPEG_BIN")
    if p and os.path.isfile(p) and os.access(p, os.X_OK):
        return p
    # 2) PATH
    w = shutil.which("ffmpeg")
    if w:
        return w
    # 3) 프로젝트 번들 (USB로 넣은 정적 바이너리)
    local = os.path.join(BASE_DIR, "ffmpeg", "bin", "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if os.path.isfile(local) and os.access(local, os.X_OK):
        return local
    # 4) imageio-ffmpeg (vendor/venv에 있을 때)
    try:
        import imageio_ffmpeg
        cand = imageio_ffmpeg.get_ffmpeg_exe()
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    except Exception:
        pass
    return None

FFMPEG_BIN = resolve_ffmpeg_bin()
def _assert_ffmpeg_ready():
    if not FFMPEG_BIN:
        return "ffmpeg not found (set FFMPEG_BIN / bundle ffmpeg/bin/ffmpeg / install imageio-ffmpeg)"
    if not os.path.isfile(FFMPEG_BIN):
        return f"ffmpeg not found at path: {FFMPEG_BIN}"
    if not os.access(FFMPEG_BIN, os.X_OK):
        return f"ffmpeg not executable: {FFMPEG_BIN}"
    return None

def _wants_json():
    # API 호출은 대부분 JSON 기대. Accept 헤더나 경로로 구분.
    return request.path.startswith(("/generate","/analyze_user","/evaluate","/sentences"))

app = Flask(__name__)
app.secret_key = 'vocapod_secret_key_2025'  # 세션 추적용
CORS(app)

@app.route("/")
def index():
    return render_template("index.html")


@app.errorhandler(404)
def not_found(e):
    if _wants_json():
        return jsonify({"error":"not found","path":request.path}), 404
    return e

@app.errorhandler(405)
def method_not_allowed(e):
    if _wants_json():
        return jsonify({"error":"method not allowed","path":request.path}), 405
    return e

@app.errorhandler(500)
def internal_err(e):
    if _wants_json():
        return jsonify({"error":"internal server error"}), 500
    return e


# 세션 진행상황 API (GET: 조회, POST: 갱신)
@app.route("/session_status", methods=["GET", "POST"])
def session_status():
    if 'current_idx' not in session:
        session['current_idx'] = 0
    if request.method == 'POST':
        data = request.get_json(force=True) if request.is_json else {}
        idx = data.get('current_idx')
        if isinstance(idx, int) and 0 <= idx < len(SENTENCES):
            session['current_idx'] = idx
    return jsonify({
        'current_idx': session.get('current_idx', 0),
        'total': len(SENTENCES)
    })


# 서버에서 관리할 문장 목록
SENTENCES = [
    {"text": "The red light is very bright."},
    {"text": "She put five fish in the pond."},
    {"text": "They think that this is theirs."},
    {"text": "He lives in a big village."},
    {"text": "She sells sea shells on the shore."},
    {"text": "I will present my present to you."},
    {"text": "Can you pick it up today?"},
    {"text": "She is an honest artist."},
    {"text": "I want to visit the library soon."},
    {"text": "Please bring the black bag back."}
]

FIXED_TEXT = SENTENCES[0]["text"]

# 정적 디렉터리 절대경로 헬퍼
STATIC_DIR = app.static_folder  # e.g. "<프로젝트루트>/static"

def static_path(*parts):
    # 모든 정적산출물은 반드시 여기에 저장. 나중에 학생 음성 입력하는 음성도 넣을 수 있게 확장성 고려 patch
    return os.path.join(STATIC_DIR, *parts)

# 기존: TTS_WAV = "static/tts.wav" / USER_WAV = "static/user.wav"
# 절대경로로 변경
TTS_WAV = static_path("tts.wav")
USER_WAV = static_path("user.wav")

# 문장 목록 반환 API
@app.route("/sentences", methods=["GET"])
def get_sentences():
    return jsonify(SENTENCES)

def tts_path_for_text(text: str):
    key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    # 기존: os.path.join("static", f"tts_{key}.wav")
    wav_path = static_path(f"tts_{key}.wav")
    return key, wav_path

def generate_tts(wav_path, text=FIXED_TEXT):
    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    mp3_path = os.path.join(STATIC_DIR, f"temp_{uuid.uuid4().hex}.mp3")  # temp도 static 폴더로
    tts = gTTS(text, lang='en')
    tts.save(mp3_path)
    subprocess.run([
        FFMPEG_BIN, "-y", "-loglevel", "error",
        "-i", mp3_path,
        "-ac", "1", "-ar", "16000", "-f", "wav",
        wav_path
    ], check=True)
    os.remove(mp3_path)

def _clean_floats(arr):
    out = []
    for v in arr:
        try:
            fv = float(v)
            if np.isnan(fv) or np.isinf(fv):
                fv = 0.0
            out.append(fv)
        except Exception:
            out.append(0.0)
    return out

def extract_rms(wav_path):
    rate, data = wavfile.read(wav_path)
    if data.ndim > 1:
        data = data.mean(axis=1)
    data = data.astype(np.float32, copy=False)

    maxv = float(np.max(np.abs(data))) if data.size else 0.0
    if maxv > 0:
        data = data / maxv  # [-1,1] 정규화
    # maxv==0이면 무음. 정규화 스킵(그대로 0들)

    window_size = 2048
    n = len(data)
    if n == 0:
        return []

    rms_vals = []
    i = 0
    while i < n:
        j = min(i + window_size, n)
        seg = data[i:j]
        rms_vals.append(float(np.sqrt(np.mean(seg * seg))))  # 0이면 0 반환
        i = j
    return _clean_floats(rms_vals)

# 정확도(유사도) 계산 함수 추가
def calculate_similarity(rms1, rms2):
    min_len = min(len(rms1), len(rms2))
    if min_len == 0:
        return 0.0
    arr1 = np.array(rms1[:min_len])
    arr2 = np.array(rms2[:min_len])
    similarity = np.dot(arr1, arr2) / (np.linalg.norm(arr1) * np.linalg.norm(arr2) + 1e-8)
    return float(similarity)


def tokenize_and_normalize(text):
    # Keep alphanumerics, split on whitespace after lowering
    words = []
    for raw in text.strip().split():
        tok = re.sub(r"[^a-z0-9]", "", raw.lower())
        if tok:
            words.append(tok)
        else:
            # Preserve position with empty token to keep alignment similar to client behavior
            words.append("")
    return words


def evaluate_words(sentence_text, recognized_text):
    target_raw_words = sentence_text.split()
    recognized_raw_words = recognized_text.split() if recognized_text else []
    target_tokens = tokenize_and_normalize(sentence_text)
    recognized_tokens = tokenize_and_normalize(recognized_text) if recognized_text else []
    max_len = len(target_tokens)
    correct_flags = []
    for i in range(max_len):
        t = target_tokens[i] if i < len(target_tokens) else ""
        r = recognized_tokens[i] if i < len(recognized_tokens) else ""
        correct_flags.append(bool(t and r and t == r))
    percent = (sum(correct_flags) / max_len * 100.0) if max_len else 0.0
    return {
        "target_words": target_raw_words,
        "recognized_words": recognized_raw_words,
        "correct": correct_flags,
        "percent": percent
    }



@app.route("/generate", methods=["POST"])
def generate():
    err = _assert_ffmpeg_ready()
    if err:
        return jsonify({"error": err}), 500
    try:
        data = request.get_json(force=True) if request.is_json else {}
        text = data.get("text", FIXED_TEXT)
        key, path = tts_path_for_text(text)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            generate_tts(path, text)  # 내부에서 ffmpeg 호출
        rms = extract_rms(path)
        url = url_for('static', filename=f"tts_{key}.wav", _external=False)
        return jsonify({"rms": rms, "url": url, "key": key})
    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500



# 앱 시작 시 한 번
logging.basicConfig(level=logging.INFO)
TMP_DIR = os.path.join(STATIC_DIR, "tmp")
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

def _assert_writable(path_dir):
    try:
        os.makedirs(path_dir, exist_ok=True)
        test = os.path.join(path_dir, ".__perm.test")
        with open(test, "wb") as f: f.write(b"x")
        os.remove(test)
        return None
    except Exception as e:
        return f"write permission error at {path_dir}: {e}"

def _file_size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return -1

def _looks_like_wav(path):
    try:
        with open(path, "rb") as f:
            sig = f.read(12)
        # RIFF....WAVE 헤더
        return len(sig) >= 12 and sig[:4] == b"RIFF" and sig[8:12] == b"WAVE"
    except Exception:
        return False

@app.route("/analyze_user", methods=["POST"])
def analyze_user():
    # 0) ffmpeg 사전 점검
    if not FFMPEG_BIN or not os.path.isfile(FFMPEG_BIN) or not os.access(FFMPEG_BIN, os.X_OK):
        return jsonify({"error":"ffmpeg not ready","detail":str(FFMPEG_BIN)}), 500

    # 1) 업로드 존재/권한 점검
    if "audio" not in request.files:
        return jsonify({"error": "No audio uploaded"}), 400
    err = _assert_writable(TMP_DIR)
    if err:
        return jsonify({"error": err}), 500

    # 2) 요청별 고유 경로
    rid = uuid.uuid4().hex
    raw_ext = os.path.splitext(request.files["audio"].filename or "audio.webm")[1] or ".webm"
    raw_path = os.path.join(TMP_DIR, f"u_{rid}{raw_ext}")
    out_path = os.path.join(TMP_DIR, f"wav_{rid}.wav")

    # 3) 업로드 저장 (0바이트 차단)
    try:
        raw = request.files["audio"]
        raw.save(raw_path)
        sz = _file_size(raw_path)
        if sz <= 0:
            return jsonify({"error":"empty upload","path": os.path.basename(raw_path)}), 400
    except Exception as e:
        return jsonify({"error":"save failed","detail":str(e)}), 500

    # 4) ffmpeg 변환
    try:
        cp = subprocess.run([
            FFMPEG_BIN, "-y", "-loglevel", "error",
            "-i", raw_path,
            "-ac", "1", "-ar", "16000", "-f", "wav",
            out_path
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        return jsonify({"error":"ffmpeg convert failed",
                        "stderr": (e.stderr or b"").decode("utf-8","ignore")}), 500
    except Exception as e:
        return jsonify({"error":"ffmpeg exec error", "detail":str(e)}), 500

    # 5) 산출물 검증 (0바이트/헤더)
    out_sz = _file_size(out_path)
    if out_sz <= 0 or not _looks_like_wav(out_path):
        return jsonify({"error":"invalid wav output","size":out_sz}), 500

    # 6) 기준 TTS 확보
    tts_key = request.form.get("tts_key", type=str)
    if tts_key:
        tts_path = static_path(f"tts_{tts_key}.wav")
        if not os.path.exists(tts_path):
            return jsonify({"error": f"missing TTS reference", "key": tts_key}), 400
    else:
        tts_path = TTS_WAV if os.path.exists(TTS_WAV) else None
        if tts_path is None:
            return jsonify({"error":"TTS not generated. call /generate first."}), 400

    # 7) 분석
    try:
        user_rms = extract_rms(out_path)
        tts_rms  = extract_rms(tts_path)
        similarity = calculate_similarity(user_rms, tts_rms)
        return jsonify({
            "user_rms": _clean_floats(user_rms),
            "tts_rms":  _clean_floats(tts_rms),
            "similarity": float(similarity)
        })
    except Exception as e:
        import traceback
        return jsonify({"error":"analyze failed", "detail":str(e),
                        "trace": traceback.format_exc()}), 500
    finally:
        # 8) 임시파일 정리 (필요 시 주석 처리)
        try: os.remove(raw_path)
        except Exception: pass
        try: os.remove(out_path)
        except Exception: pass

@app.route("/evaluate", methods=["POST"])
def evaluate():
    """Word-level correctness & percent accuracy for a recognized sentence.
    Expected JSON: { sentence: "...", recognized: "..." }
    """
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "Invalid JSON"}), 400

    sentence = data.get("sentence", "") if isinstance(data, dict) else ""
    recognized = data.get("recognized", "") if isinstance(data, dict) else ""
    if not sentence:
        return jsonify({"error": "Missing 'sentence'"}), 400

    result = evaluate_words(sentence, recognized)
    return jsonify(result)




if __name__ == "__main__":
    # 외부 접속 허용 (0.0.0.0), 포트 8000
    app.run(host="0.0.0.0", port=8000, debug=True)
