import os
import re
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import requests
import yt_dlp

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

YOUTUBE_WATCH = "https://youtube.com" + "/watch?v="

PIPED_INSTANCES = [
    "https://kavin.rocks",
    "https://adminforge.de",
    "https://projectsegfau.lt",
    "https://r4fo.com"
]

INVIDIOUS_INSTANCES = [
    "https://nadeko.net",
    "https://nerdvpn.de",
    "https://yewtu.be",
    "https://privacyredirect.com"
]

def extract_video_id(url):
    if re.match(r"^[a-zA-Z0-9_-]{11}$", url):
        return url
    match = re.search(r"(?:youtube\.com\/(?:watch\?v=|embed\/|v\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})", url)
    return match.group(1) if match else None

def fetch_audio_source(video_id):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    # Jalur 1: Piped API
    for base in PIPED_INSTANCES:
        try:
            r = requests.get(f"{base}/streams/{video_id}", headers=headers, timeout=5)
            if r.status_code == 200:
                data = r.json()
                audio_streams = data.get("audioStreams", [])
                if audio_streams:
                    m4a = [a for a in audio_streams if "mp4" in a.get("mimeType", "")]
                    chosen = sorted(m4a or audio_streams, key=lambda x: x.get("bitrate", 0), reverse=True)[0]
                    return {
                        "id": video_id,
                        "title": data.get("title", f"YouTube ({video_id})"),
                        "duration": data.get("duration", 0),
                        "thumbnail": data.get("thumbnailUrl", ""),
                        "stream_url": chosen.get("url"),
                        "mime": chosen.get("mimeType", "audio/mp4")
                    }
        except Exception:
            continue

    # Jalur 2: Invidious API
    for base in INVIDIOUS_INSTANCES:
        try:
            r = requests.get(f"{base}/api/v1/videos/{video_id}", headers=headers, timeout=5)
            if r.status_code == 200:
                data = r.json()
                adaptive = data.get("adaptiveFormats", [])
                audio_streams = [f for f in adaptive if "audio" in f.get("type", "")]
                if audio_streams:
                    m4a = [a for a in audio_streams if "mp4" in a.get("type", "")]
                    chosen = sorted(m4a or audio_streams, key=lambda x: int(x.get("bitrate", 0)), reverse=True)[0]
                    return {
                        "id": video_id,
                        "title": data.get("title", f"YouTube ({video_id})"),
                        "duration": data.get("lengthSeconds", 0),
                        "thumbnail": "",
                        "stream_url": chosen.get("url"),
                        "mime": chosen.get("type", "audio/mp4")
                    }
        except Exception:
            continue

    # Jalur 3: yt-dlp langsung
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "extractor_args": {"youtube": {"player_client": ["tv_embedded", "mediaconnect"]}}
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(YOUTUBE_WATCH + video_id, download=False)
        return {
            "id": info.get("id"),
            "title": info.get("title"),
            "duration": info.get("duration"),
            "thumbnail": info.get("thumbnail"),
            "stream_url": info.get("url"),
            "mime": "audio/mp4"
        }

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "ok", "message": "iPad Karaoke Backend Ready!"})

@app.route("/api/info", methods=["GET"])
def get_info():
    url = request.args.get("url", "").strip()
    vid = extract_video_id(url)
    if not vid:
        return jsonify({"error": "Link YouTube tidak valid"}), 400

    try:
        data = fetch_audio_source(vid)
        return jsonify({
            "id": data["id"],
            "title": data["title"],
            "duration": data["duration"],
            "thumbnail": data["thumbnail"],
            "audio_ready": True
        })
    except Exception as e:
        return jsonify({"error": f"Gagal mengambil audio YouTube: {str(e)}"}), 500

@app.route("/api/stream", methods=["GET"])
def stream_audio():
    url = request.args.get("url", "").strip()
    vid = extract_video_id(url)
    if not vid:
        return "Invalid YouTube ID", 400

    try:
        data = fetch_audio_source(vid)
        stream_url = data["stream_url"]
        mime_type = data.get("mime", "audio/mp4").split(";")[0]

        req_headers = {"User-Agent": "Mozilla/5.0"}
        if "Range" in request.headers:
            req_headers["Range"] = request.headers["Range"]

        upstream = requests.get(stream_url, headers=req_headers, stream=True, timeout=15)

        excluded_headers = {"content-encoding", "content-length", "transfer-encoding", "connection"}
        headers = [
            (name, value) for (name, value) in upstream.raw.headers.items()
            if name.lower() not in excluded_headers
        ]
        headers.append(("Access-Control-Allow-Origin", "*"))
        headers.append(("Accept-Ranges", "bytes"))

        def generate():
            for chunk in upstream.iter_content(chunk_size=16384):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=upstream.status_code,
            headers=headers,
            content_type=upstream.headers.get("Content-Type", mime_type)
        )
    except Exception as e:
        return str(e), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
