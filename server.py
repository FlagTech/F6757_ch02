"""FastAPI web server for the PDF watermark tool."""

import asyncio
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from watermark import add_watermark

CACHE_DIR = Path("cache")

# upload_id → {"input": Path, "output": Path | None, "output_name": str}
_registry: dict[str, dict] = {}

app = FastAPI(title="PDF Watermark")


@app.on_event("startup")
async def _startup() -> None:
    CACHE_DIR.mkdir(exist_ok=True)


app.mount("/front_end", StaticFiles(directory="front_end"), name="front_end")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse("front_end/index.html")


@app.post("/api/upload")
async def upload_pdf(file: UploadFile) -> dict:
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    uid = uuid.uuid4().hex
    safe_name = Path(file.filename or "upload.pdf").name
    dest = CACHE_DIR / f"{uid}_{safe_name}"

    content = await file.read()
    dest.write_bytes(content)

    stem = Path(safe_name).stem
    _registry[uid] = {"input": dest, "output": None, "output_name": stem + "_wm"}

    return {"upload_id": uid, "original_name": safe_name, "suggested_output": stem + "_wm"}


class WatermarkRequest(BaseModel):
    upload_id: str
    output_name: str
    watermark_text: str = "Confidential"


@app.post("/api/watermark")
async def process_watermark(req: WatermarkRequest) -> dict:
    entry = _registry.get(req.upload_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Upload not found.")

    safe_output_name = Path(req.output_name).name or "output_wm"
    output_path = CACHE_DIR / f"{safe_output_name}.pdf"

    await asyncio.to_thread(
        add_watermark,
        entry["input"],
        req.watermark_text,
        output_path,
    )

    entry["output"] = output_path
    entry["output_name"] = safe_output_name

    return {"download_url": f"/api/download/{req.upload_id}"}


@app.get("/api/download/{upload_id}")
async def download(upload_id: str) -> FileResponse:
    entry = _registry.get(upload_id)
    if entry is None or entry["output"] is None:
        raise HTTPException(status_code=404, detail="File not found.")

    output_filename = entry["output_name"] + ".pdf"
    filename_encoded = quote(output_filename, safe="")
    return FileResponse(
        entry["output"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename_encoded}",
            "Cache-Control": "no-store",
        },
    )
