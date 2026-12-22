import os, uuid, pathlib
import subprocess
import shutil

if not shutil.which("ffmpeg"):
    try:
        subprocess.run(["apt-get", "update"], check=False, timeout=60)
        subprocess.run(["apt-get", "install", "-y", "ffmpeg"], check=False, timeout=180)
    except Exception:
        pass
        import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
import edge_tts

DEEPL_KEY = os.environ.get("DEEPL_KEY", "")
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

LANG_MAP = {
    "🇫🇷 Français":"FR","🇬🇧 Anglais":"EN","🇩🇪 Allemand":"DE","🇯🇵 Japonais":"JA",
    "🇧🇷 Brésilien":"PT-BR","🇲🇽 Mexicain":"ES","🇷🇺 Russe":"RU","🇪🇸 Espagnol":"ES",
    "🇮🇹 Italien":"IT","🇰🇷 Coréen":"KO","🇨🇳 Chinois":"ZH","🇸🇦 Arabe":"AR",
    "🇮🇳 Hindi":"HI","🇹🇷 Turc":"TR","🇳🇱 Néerlandais":"NL","🇵🇱 Polonais":"PL",
}

VOICE_MAP = {
    "🇫🇷 Français":"fr-FR-DeniseNeural","🇬🇧 Anglais":"en-US-AriaNeural",
    "🇩🇪 Allemand":"de-DE-KatjaNeural","🇯🇵 Japonais":"ja-JP-NanamiNeural",
    "🇧🇷 Brésilien":"pt-BR-FranciscaNeural","🇲🇽 Mexicain":"es-MX-DaliaNeural",
    "🇷🇺 Russe":"ru-RU-SvetlanaNeural","🇪🇸 Espagnol":"es-ES-ElviraNeural",
    "🇮🇹 Italien":"it-IT-ElsaNeural","🇰🇷 Coréen":"ko-KR-SunHiNeural",
    "🇨🇳 Chinois":"zh-CN-XiaoxiaoNeural","🇸🇦 Arabe":"ar-SA-ZariyahNeural",
}

class TranslateReq(BaseModel):
    text: str
    lang: str

class TTSReq(BaseModel):
    text: str
    lang: str = ""
    voice: str = ""
    rate: str = "+12%"
    pitch: str = "+6Hz"

@app.get("/")
def home():
    return {"status":"ok","service":"doublo-gateway"}
@app.post("/translate")
async def translate(req: TranslateReq):
    target = LANG_MAP.get(req.lang,"EN")
    if not req.text or target=="FR":
        return {"translated":req.text}
    if not DEEPL_KEY:
        return {"translated":req.text,"error":"DEEPL_KEY manquante"}
    async with httpx.AsyncClient() as client:
        r = await client.post(
            "https://api-free.deepl.com/v2/translate",
            headers={"Authorization":f"DeepL-Auth-Key {DEEPL_KEY}"},
            data={"text":req.text,"target_lang":target},
            timeout=30
        )
        if r.status_code!=200:
            return {"translated":req.text,"error":r.text}
        return {"translated":r.json()["translations"][0]["text"]}

@app.post("/tts")
async def tts(req: TTSReq):
    import re
    voice = req.voice if re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural", req.voice or "") else VOICE_MAP.get(req.lang,"en-US-AriaNeural")
    rate = req.rate if re.fullmatch(r"[+-]\d{1,3}%", req.rate or "") else "+12%"
    pitch = req.pitch if re.fullmatch(r"[+-]\d{1,3}Hz", req.pitch or "") else "+6Hz"
    if not req.text:
        return {"error":"texte vide"}
    communicate = edge_tts.Communicate(req.text, voice, rate=rate, pitch=pitch)
    audio_bytes = b""
    async for chunk in communicate.stream():
        if chunk["type"]=="audio":
            audio_bytes += chunk["data"]
    from fastapi.responses import Response
    return Response(content=audio_bytes, media_type="audio/mpeg")
import subprocess
import tempfile
from fastapi.responses import FileResponse

class DownloadReq(BaseModel):
    url: str

@app.post("/download")
async def download(req: DownloadReq):
    url = req.url
    if not url.startswith("http"):
        return {"error": "URL invalide"}
    tmp = tempfile.mkdtemp()
    out = f"{tmp}/video.mp4"
    try:
        subprocess.run(
            ["yt-dlp", "-f", "mp4", "-o", out, url],
            capture_output=True, timeout=120, check=True
        )
    except subprocess.TimeoutExpired:
        return {"error": "Téléchargement trop long"}
    except subprocess.CalledProcessError as e:
        return {"error": "Téléchargement impossible", "details": e.stderr.decode()[:300]}
    if not os.path.exists(out):
        return {"error": "Fichier introuvable"}
    return FileResponse(out, media_type="video/mp4", filename="video.mp4")
DEEPGRAM_KEY = os.environ.get("DEEPGRAM_KEY", "")

class TranscribeReq(BaseModel):
    url: str

@app.post("/transcribe")
async def transcribe(req: TranscribeReq):
    url = req.url
    if not url.startswith("http"):
        return {"error": "URL invalide"}
    if not DEEPGRAM_KEY:
        return {"error": "DEEPGRAM_KEY manquante"}
    tmp = tempfile.mkdtemp()
    video = f"{tmp}/video.mp4"
    audio = f"{tmp}/audio.mp3"
    try:
        subprocess.run(
            ["yt-dlp", "-f", "mp4", "-o", video, url],
            capture_output=True, timeout=120, check=True
        )
    except Exception as e:
        return {"error": "Téléchargement impossible", "details": str(e)[:300]}
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", video, "-vn", "-acodec", "mp3", audio],
            capture_output=True, timeout=120, check=True
        )
    except Exception as e:
        return {"error": "Extraction audio impossible", "details": str(e)[:300]}
    try:
        with open(audio, "rb") as f:
            audio_bytes = f.read()
        async with httpx.AsyncClient() as client:
            r = await client.post(
                "https://api.deepgram.com/v1/listen?language=fr&punctuate=true",
                headers={
                    "Authorization": f"Token {DEEPGRAM_KEY}",
                    "Content-Type": "audio/mpeg"
                },
                content=audio_bytes,
                timeout=120
            )
            if r.status_code != 200:
                return {"error": "Deepgram erreur", "details": r.text[:300]}
            data = r.json()
            text = data["results"]["channels"][0]["alternatives"][0]["transcript"]
            return {"text": text}
    except Exception as e:
        return {"error": "Transcription impossible", "details": str(e)[:300]}
class GenerateReq(BaseModel):
    url: str
    lang: str = "🇬🇧 Anglais"

@app.post("/generate")
async def generate(req: GenerateReq):
    url = req.url
    lang = req.lang
    if not url.startswith("http"):
        return {"error": "URL invalide"}
    tmp = tempfile.mkdtemp()
    video = f"{tmp}/video.mp4"
    audio = f"{tmp}/audio.mp3"
    voice = f"{tmp}/voice.mp3"
    out = f"{tmp}/output.mp4"

    try:
        subprocess.run(["yt-dlp","-f","mp4","-o",video,url],
                       capture_output=True,timeout=120,check=True)
    except Exception as e:
        return {"error":"Téléchargement impossible","details":str(e)[:300]}

    try:
        subprocess.run(["ffmpeg","-y","-i",video,"-vn","-acodec","mp3",audio],
                       capture_output=True,timeout=120,check=True)
    except Exception as e:
        return {"error":"Extraction audio impossible","details":str(e)[:300]}

    with open(audio,"rb") as f:
        ab = f.read()
    async with httpx.AsyncClient() as client:
        r = await client.post(
            "https://api.deepgram.com/v1/listen?language=fr&punctuate=true",
            headers={"Authorization":f"Token {DEEPGRAM_KEY}","Content-Type":"audio/mpeg"},
            content=ab, timeout=120
        )
        if r.status_code != 200:
            return {"error":"Deepgram","details":r.text[:300]}
        data = r.json()
    text = data["results"]["channels"][0]["alternatives"][0]["transcript"]
    if not text:
        return {"error":"Aucun texte détecté"}

    target = LANG_MAP.get(lang,"EN")
    async with httpx.AsyncClient() as client:
        r = await client.post(
            "https://api-free.deepl.com/v2/translate",
            headers={"Authorization":f"DeepL-Auth-Key {DEEPL_KEY}"},
            data={"text":text,"target_lang":target}, timeout=30
        )
        translated = r.json()["translations"][0]["text"] if r.status_code==200 else text

    voice_code = VOICE_MAP.get(lang,"en-US-AriaNeural")
    comm = edge_tts.Communicate(translated, voice_code)
    with open(voice,"wb") as f:
        async for chunk in comm.stream():
            if chunk["type"]=="audio":
                f.write(chunk["data"])

    try:
        subprocess.run([
            "ffmpeg","-y","-i",video,"-i",voice,
            "-vf","hflip","-c:v","libx264","-c:a","aac",
            "-map","0:v:0","-map","1:a:0","-shortest",
            out
        ], capture_output=True, timeout=300, check=True)
    except Exception as e:
        return {"error":"Montage impossible","details":str(e)[:300]}

    return FileResponse(out, media_type="video/mp4", filename="doublo.mp4")
import uuid, pathlib
from fastapi import UploadFile, File

UPLOAD_DIR = pathlib.Path("/tmp/doublo_videos")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@app.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    vid = uuid.uuid4().hex
    path = UPLOAD_DIR / f"{vid}.mp4"
    with open(path, "wb") as f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
    return {"id": vid, "url": f"/video/{vid}"}

@app.get("/video/{vid}")
def get_video(vid: str):
    path = UPLOAD_DIR / f"{vid}.mp4"
    if not path.exists():
        return {"error": "not found"}
    from fastapi.responses import FileResponse
    return FileResponse(path, media_type="video/mp4")
