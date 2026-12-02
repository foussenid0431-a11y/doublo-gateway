import os, time, uuid
import httpx
from fastapi import FastAPI, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse

app = FastAPI(title="Doublo Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET = os.environ.get("DOUBLO_SECRET", "change-moi")

ENGINE = {"url": None, "last_seen": 0.0}


def engine_online() -> bool:
    return bool(ENGINE["url"]) and (time.time() - ENGINE["last_seen"] < 300)


@app.post("/register")
async def register(url: str = Form(...), secret: str = Form(...)):
    if secret != SECRET:
        return JSONResponse({"error": "cle invalide"}, status_code=403)
    ENGINE["url"] = url.rstrip("/")
    ENGINE["last_seen"] = time.time()
    return {"ok": True, "url": ENGINE["url"]}


@app.post("/heartbeat")
async def heartbeat(secret: str = Form(...)):
    if secret != SECRET:
        return JSONResponse({"error": "cle invalide"}, status_code=403)
    ENGINE["last_seen"] = time.time()
    return {"ok": True}


@app.get("/engine")
async def engine_status():
    return {"online": engine_online()}


@app.post("/job")
async def create_job(request: Request):
    if not engine_online():
        return JSONResponse(
            {"error": "Le moteur n'est pas allume. Ouvre le notebook Colab."},
            status_code=503,
        )
    payload = await request.json()
    payload["job_id"] = str(uuid.uuid4())
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{ENGINE['url']}/start", json=payload)
        r.raise_for_status()
    return {"job_id": payload["job_id"]}


@app.get("/job/{jid}")
async def job_status(jid: str):
    if not engine_online():
        return JSONResponse({"error": "Moteur hors ligne"}, status_code=503)
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{ENGINE['url']}/status/{jid}")
        return JSONResponse(r.json(), status_code=r.status_code)


@app.get("/result/{jid}/{index}")
async def job_result(jid: str, index: int):
    if not engine_online():
        return JSONResponse({"error": "Moteur hors ligne"}, status_code=503)
    client = httpx.AsyncClient(timeout=None)
    req = client.build_request("GET", f"{ENGINE['url']}/file/{jid}/{index}")
    r = await client.send(req, stream=True)

    async def body():
        async for chunk in r.aiter_bytes():
            yield chunk
        await r.aclose()
        await client.aclose()

    return StreamingResponse(
        body(),
        media_type=r.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": r.headers.get("content-disposition", "attachment")},
    )


@app.get("/")
async def root():
    return {"service": "doublo-gateway", "engine_online": engine_online()}
