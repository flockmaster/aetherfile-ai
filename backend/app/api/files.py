from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from fastapi.responses import Response

from ..parsers import get_parser
from ..services import file_service

router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/parse")
async def parse_file(
    file: UploadFile = File(...),
    api_key: str = Form(""),
    base_url: str = Form(""),
    model: str = Form(""),
):
    if not file.filename:
        raise HTTPException(status_code=422, detail="Missing filename")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=422, detail="Empty file")

    mime_type = file.content_type or ""
    parser = get_parser(file.filename, mime_type)

    try:
        content = await parser.parse(
            file_bytes,
            file.filename,
            api_key=api_key,
            base_url=base_url,
            model=model,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Parse failed: {e}",
        )

    # Determine file type label
    lower = file.filename.lower()
    if lower.endswith(".pdf"):
        file_type = "pdf"
    elif lower.endswith(".docx"):
        file_type = "docx"
    else:
        file_type = "text"

    is_scanned = file_type == "pdf" and "[OCR]" in content

    return {
        "content": content,
        "metadata": {
            "filename": file.filename,
            "file_type": file_type,
            "is_scanned": is_scanned,
            "content_length": len(content),
        },
    }


# ---- File management endpoints ----


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    api_key: str = Form(""),
    base_url: str = Form(""),
    model: str = Form(""),
):
    """Upload file → parse → chunk → embed → store (full pipeline)."""
    if not file.filename:
        raise HTTPException(status_code=422, detail="Missing filename")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=422, detail="Empty file")

    mime_type = file.content_type or ""

    try:
        result = await file_service.upload_file(
            file_bytes,
            file.filename,
            mime_type,
            api_key=api_key,
            base_url=base_url,
            model=model,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")

    return result


@router.get("/files")
async def list_files():
    """List all uploaded files (without full content)."""
    return file_service.list_files()


@router.get("/file/{file_id}")
async def get_file(file_id: str):
    """Get file detail with chunks."""
    result = file_service.get_file_detail(file_id)
    if not result:
        raise HTTPException(status_code=404, detail="File not found")
    return result


@router.get("/file/{file_id}/download")
async def download_file(file_id: str):
    """Download original file bytes."""
    detail = file_service.get_file_detail(file_id)
    if not detail:
        raise HTTPException(status_code=404, detail="File not found")

    blob = file_service.get_raw_file(file_id)
    if not blob:
        raise HTTPException(status_code=404, detail="File blob not found")

    return Response(
        content=blob,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{detail["name"]}"'},
    )


@router.delete("/file/{file_id}")
async def delete_file(file_id: str):
    """Delete file + chunks + vectors + blob."""
    success = file_service.remove_file(file_id)
    if not success:
        raise HTTPException(status_code=404, detail="File not found")
    return {"status": "deleted", "file_id": file_id}
