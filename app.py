import os
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import requests
import yt_dlp

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "ok", "message": "iPad Karaoke Backend Ready!"})

@app.route("/api/info", methods=["GET"])
def get_info():
    url = request.args.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL YouTube kosong"}), 400

    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return jsonify({
                "id": info.get("id"),
                "title": info.get("title"),
                "duration": info.get("duration"),
                "thumbnail": info.get("thumbnail"),
                "audio_ready": True
            })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/stream", methods=["GET"])
def stream_audio():
    url = request.args.get("url", "").strip()
    if not url:
        return "Missing URL", 400

    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            stream_url = info.get("url")
            http_headers = info.get("http_headers", {})

        req_headers = {}
        if "User-Agent" in http_headers:
            req_headers["User-Agent"] = http_headers["User-Agent"]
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
            content_type=upstream.headers.get("Content-Type", "audio/mp4")
        )
    except Exception as e:
        return str(e), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
