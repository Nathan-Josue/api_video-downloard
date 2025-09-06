from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yt_dlp
import tempfile
import os
import mimetypes
import uvicorn

app = FastAPI(title="Video Downloader API")

# Configuration CORS pour permettre les requêtes depuis le frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------
# MODELES
# -------------------
class VideoRequest(BaseModel):
    url: str

class DownloadRequest(BaseModel):
    url: str
    format_id: str
    ext: str  # mp4, mp3, webm...

# -------------------
# ROUTE : ANALYSE
# -------------------
@app.post("/api/video-info/")
def video_info(req: VideoRequest):
    """Analyse une URL et retourne les infos de la vidéo/audio"""
    try:
        ydl_opts = {"quiet": True, "skip_download": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(req.url, download=False)

        video_formats = []
        audio_formats = []

        for f in info.get("formats", []):
            if not f.get("format_id"):
                continue

            quality = f.get("format_note") or f.get("height") or "N/A"
            ext = f.get("ext")
            filesize = f.get("filesize") or 0
            size_str = f"{round(filesize/1024/1024, 2)} MB" if filesize else None

            entry = {
                "format_id": f["format_id"],
                "quality": str(quality),
                "ext": ext,
                "size": size_str,
            }

            if f.get("vcodec") != "none" and f.get("acodec") != "none":
                video_formats.append(entry)
            elif f.get("vcodec") == "none":
                entry["quality"] = "Audio only"
                audio_formats.append(entry)

        return {
            "title": info.get("title"),
            "thumbnail": info.get("thumbnail"),
            "duration": f"{info.get('duration', 0)}s",
            "platform": info.get("extractor_key", "unknown").lower(),
            "views": info.get("view_count", 0),
            "likes": info.get("like_count", 0),
            "video_formats": video_formats,
            "audio_formats": audio_formats,
        }

    except yt_dlp.utils.DownloadError as e:
        # Récupère automatiquement la plateforme si possible
        platform = getattr(e, "extractor_key", "la plateforme")
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de récupérer cette vidéo depuis {platform}. Certaines vidéos nécessitent un compte ou sont restreintes."
        )

    except Exception as e:
        # Toutes les autres erreurs
        raise HTTPException(
            status_code=400,
            detail=f"Erreur inattendue: {str(e)}"
        )

# -------------------
# ROUTE : TELECHARGEMENT
# -------------------
@app.post("/api/download/")
def download_video(req: DownloadRequest):
    """Télécharge et envoie directement la vidéo/audio à l'utilisateur"""

    tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=f".{req.ext}")
    tmp_file.close()

    ydl_opts = {
        "outtmpl": tmp_file.name,
        "format": req.format_id,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(req.url, download=True)

        filename = f"{info.get('title', 'media')}.{req.ext}"

        mime_type, _ = mimetypes.guess_type(filename)
        if not mime_type:
            mime_type = "application/octet-stream"

        def iterfile():
            with open(tmp_file.name, mode="rb") as file_like:
                yield from file_like
            os.remove(tmp_file.name)

        return StreamingResponse(
            iterfile(),
            media_type=mime_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        if os.path.exists(tmp_file.name):
            os.remove(tmp_file.name)
        raise HTTPException(status_code=400, detail=str(e))

if __name__ == "__main__":
    uvicorn.run("test_ytdlp:app", host="0.0.0.0", port=8000, reload=True)