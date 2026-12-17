import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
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

@app.get("/")
def home():
    return {"status":"ok","service":"doublo-gateway"}

@app.post("/translate")
async def translate(req: Request):
    data = await req.json()
    text = data.get("text","")
    lang = data.get("lang","🇬🇧 Anglais")
    target = LANG_MAP.get(lang,"EN")
    if not text or target=="FR":
        return {"translated":text}
    if not DEEPL_KEY:
        return {"translated":text,"error":"DEEPL_KEY manquante"}
    async with httpx.AsyncClient() as client:
        r = await client.post(
            "https://api-free.deepl.com/v2/translate",
            headers={"Authorization":f"DeepL-Auth-Key {DEEPL_KEY}"},
            data={"text":text,"target_lang":target},
            timeout=30
        )
        if r.status_code!=200:
            return {"translated":text,"error":r.text}
        return {"translated":r.json()["translations"][0]["text"]}

@app.post("/tts")
async def tts(req: Request):
    data = await req.json()
    text = data.get("text","")
    lang = data.get("lang","🇬🇧 Anglais")
    voice = VOICE_MAP.get(lang,"en-US-AriaNeural")
    if not text:
        return {"error":"texte vide"}
    communicate = edge_tts.Communicate(text, voice)
    audio_bytes = b""
    async for chunk in communicate.stream():
        if chunk["type"]=="audio":
            audio_bytes += chunk["data"]
    from fastapi.responses import Response
    return Response(content=audio_bytes, media_type="audio/mpeg")
