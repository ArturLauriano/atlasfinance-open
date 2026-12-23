from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from io import BytesIO

from app.schemas.contracts import (
    SimulatorFtRunRequest,
    SimulatorPdfExportRequest,
    SimulatorFtRunResponse,
    SimulatorRunRequest,
    SimulatorRunResponse,
)
from app.services.analytics_service import run_simulator, run_simulator_ft
from app.services.pdf_export_service import generate_simulator_pdf, generate_simulator_pdf_light

router = APIRouter(tags=["simulator"])


@router.post("/simulator/run", response_model=SimulatorRunResponse)
def simulator_run(payload: SimulatorRunRequest) -> SimulatorRunResponse:
    try:
        return run_simulator(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulator/run-ft", response_model=SimulatorFtRunResponse)
def simulator_run_ft(payload: SimulatorFtRunRequest) -> SimulatorFtRunResponse:
    try:
        return run_simulator_ft(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulator/export-pdf")
def simulator_export_pdf(payload: SimulatorPdfExportRequest) -> StreamingResponse:
    try:
        template = str(payload.template or "classic").lower()
        if template == "light":
            pdf_bytes = generate_simulator_pdf_light(payload)
        else:
            pdf_bytes = generate_simulator_pdf(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    safe_name = "".join(ch for ch in payload.portfolio_name if ch.isalnum() or ch in {"_", "-", " "}).strip()
    filename = f"{safe_name or 'Carteira'}_relatorio.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""},
    )
