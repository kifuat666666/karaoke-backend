import os
import re
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import requests
import yt_dlp

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

PIPED_INSTANCES = [
    "https://kavin.rocks",
    "https://adminforge.de",
    "https://projectsegfau.lt",
    "https://projectsegfau.lt",
    "https://r4fo.com"
]

def extract_video_id(url):
    if re.match(r"^[a-zA-Z0-9_-]{11}$", url):
        return url
    match = re.search(r"(?:youtube\.com\/(?:watch\?v=|embed\/|v\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})", url)
    return match.group(1) if match else None

def fetch_from_piped(video_id):
    headers = {"User-Agent": "Mozilla/5.0"}
    for base in PIPED_INSTANCES:
        try:
            r = requests.get(f"{base}/streams/{video_id}", headers=headers, timeout=8)
            if r.status_code == 200:
                data = r.json()
                audio_streams = data.get("audioStreams", [])
                if audio_streams:
                    # Pilih kualitas audio terbaik (m4a/webm)
                    m4a = [a for a in audio_streams if "mp4" in a.get("mimeType", "")]
                    chosen = sorted(m4a or audio_streams, key=lambda x: x.get("bitrate", 0), reverse=True)[0]
                    return {
                        "id": video_id,
                        "title": data.get("title", f"YouTube ({video_id})"),
                        "duration": data.get("duration", 0),
                        "thumbnail": data.get("thumbnailUrl", ""),
                        "stream_url": chosen.get("url"),
                        "mime": chosen.get("mimeType", "audio/mp4"),
                        "source": base
                    }
        except Exception:
            continue
    return None

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "ok", "message": "iPad Karaoke Backend Ready (Piped + Fallback)!"})

@app.route("/api/info", methods=["GET"])
def get_info():
    url = request.args.get("url", "").strip()
    vid = extract_video_id(url)
    if not vid:
        return jsonify({"error": "Link YouTube tidak valid"}), 400

    piped_data = fetch_from_piped(vid)
    if piped_data:
        return jsonify({
            "id": piped_data["id"],
            "title": piped_data["title"],
            "duration": piped_data["duration"],
            "thumbnail": piped_data["thumbnail"],
            "audio_ready": True
        })

    # Fallback ke yt-dlp jika semua instance Piped sibuk
    try:
        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "extractor_args": {"youtube": {"player_client": ["tv_embedded", "mediaconnect"]}}
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"https://youtube.com{vid}", download=False)
            return jsonify({
                "id": info.get("id"),
                "title": info.get("title"),
                "duration": info.get("duration"),
                "thumbnail": info.get("thumbnail"),
                "audio_ready": True
            })
    except Exception as e:
        return jsonify({"error": f"Server YouTube membatasi akses sementara: {str(e)}"}), 500

@app.route("/api/stream", methods=["GET"])
def stream_audio():
    url = request.args.get("url", "").strip()
    vid = extract_video_id(url)
    if not vid:
        return "Invalid YouTube ID", 400

    stream_url = None
    mime_type = "audio/mp4"

    piped_data = fetch_from_piped(vid)
    if piped_data and piped_data.get("stream_url"):
        stream_url = piped_data["stream_url"]
        mime_type = piped_data.get("mime", "audio/mp4").split(";")[0]
    else:
        try:
            ydl_opts = {
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "quiet": True,
                "no_warnings": True,
                "extractor_args": {"youtube": {"player_client": ["tv_embedded", "mediaconnect"]}}
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"https://youtube.com{vid}", download=False)
                stream_url = info.get("url")
        except Exception as e:
            return str(e), 500

    try:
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
