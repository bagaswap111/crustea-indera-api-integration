import os
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from fastapi import FastAPI, Query, HTTPException, Response, Request
import httpx
from dotenv import load_dotenv

load_dotenv()

# Konfigurasi logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Konstanta
PARTNER_API_BASE_URL = os.getenv("PARTNER_API_BASE_URL", "https://2368913-api.inderaagri.id").rstrip('/')
PARTNER_API_KEY = os.getenv("PARTNER_API_KEY")
if not PARTNER_API_KEY:
    raise RuntimeError("Environment variable PARTNER_API_KEY tidak diset")

EXTERNAL_ENDPOINT = f"{PARTNER_API_BASE_URL}/v1/farm-service/partner/stream-data"
MAX_DAYS_RANGE = 7
HTTPX_TIMEOUT = float(os.getenv("HTTPX_TIMEOUT", "30.0"))

app = FastAPI(
    title="Stream Data Partner Proxy",
    description="Proxy service untuk mengelola Stream Data Partner API dengan validasi dan keamanan",
    version="1.0.0"
)

# Middleware Request ID
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", os.urandom(4).hex())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response

def parse_rfc3339_to_utc(dt_str: str) -> datetime:
    """
    Parse string RFC3339/ISO8601 ke datetime UTC.
    Mendukung format: Z, +07, +0700, +07:00
    """
    pattern = r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}(?::?\d{2})?)$'
    if not re.match(pattern, dt_str):
        raise ValueError("Format datetime harus RFC3339/ISO8601 dengan T dan Z atau offset (contoh: 2026-03-20T00:00:00Z atau 2026-03-20T00:00:00+07:00)")
    
    # Normalisasi offset
    normalized = dt_str.replace('Z', '+00:00')
    # Ubah +07 atau +0700 menjadi +07:00
    if re.match(r'.*[+-]\d{2}$', normalized):  # +07
        normalized = re.sub(r'([+-]\d{2})$', r'\1:00', normalized)
    elif re.match(r'.*[+-]\d{4}$', normalized):  # +0700
        normalized = re.sub(r'([+-]\d{2})(\d{2})$', r'\1:\2', normalized)
    
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt

def normalize_datetime_to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt

def format_datetime_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

def validate_time_range(start: Optional[datetime], end: Optional[datetime]) -> Tuple[datetime, datetime]:
    now_utc = datetime.now(timezone.utc)
    
    if start is None and end is None:
        return now_utc - timedelta(hours=24), now_utc
    
    if start is None:
        # end tidak boleh None di sini karena case di atas sudah handle
        if end is None:
            end_utc = now_utc
        else:
            end_utc = normalize_datetime_to_utc(end)
            if end_utc is None:
                end_utc = now_utc
        if end_utc > now_utc:
            end_utc = now_utc
        return end_utc - timedelta(hours=24), end_utc
    
    if end is None:
        start_utc = normalize_datetime_to_utc(start)
        if start_utc is None:
            start_utc = now_utc - timedelta(hours=24)
        if start_utc > now_utc:
            raise HTTPException(status_code=400, detail="start_time tidak boleh melebihi waktu sekarang")
        return start_utc, now_utc
    
    # Keduanya ada
    start_utc = normalize_datetime_to_utc(start)
    end_utc = normalize_datetime_to_utc(end)
    if start_utc is None or end_utc is None:
        raise HTTPException(status_code=400, detail="Invalid datetime")
    if start_utc > end_utc:
        raise HTTPException(status_code=400, detail="start_time harus <= end_time")
    delta = end_utc - start_utc
    if delta.days > MAX_DAYS_RANGE:
        raise HTTPException(status_code=400, detail=f"Rentang waktu tidak boleh melebihi {MAX_DAYS_RANGE} hari")
    return start_utc, end_utc

@app.get("/stream-data")
async def get_stream_data(
    request: Request,
    gateway_serial_no: str = Query(..., description="Serial number gateway yang terotorisasi"),
    device_stream_serial_no: Optional[str] = Query(None, description="Filter device spesifik"),
    start_time: Optional[str] = Query(None, description="Waktu awal (RFC3339/ISO8601)"),
    end_time: Optional[str] = Query(None, description="Waktu akhir (RFC3339/ISO8601)"),
):
    # Validasi gateway_serial_no
    if not gateway_serial_no or not gateway_serial_no.strip():
        raise HTTPException(status_code=400, detail="gateway_serial_no tidak boleh kosong")
    
    # Parsing waktu
    start_dt = None
    end_dt = None
    try:
        if start_time:
            start_dt = parse_rfc3339_to_utc(start_time)
        if end_time:
            end_dt = parse_rfc3339_to_utc(end_time)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    start_utc, end_utc = validate_time_range(start_dt, end_dt)
    start_str = format_datetime_utc(start_utc)
    end_str = format_datetime_utc(end_utc)
    
    # Query params
    params = {
        "gateway_serial_no": gateway_serial_no.strip(),
        "device_stream_serial_no": device_stream_serial_no.strip() if device_stream_serial_no else None,
        "start_time": start_str,
        "end_time": end_str,
    }
    params = {k: v for k, v in params.items() if v is not None}
    
    headers = {
        "X-API-Key": PARTNER_API_KEY,
        "Accept": "application/json",
        "User-Agent": "StreamDataProxy/1.0"
    }
    
    request_id = getattr(request.state, "request_id", "unknown")
    logger.info(f"ReqID={request_id} - Forwarding: gateway={gateway_serial_no}, start={start_str}, end={end_str}")
    
    max_retries = 1
    for attempt in range(max_retries + 1):
        async with httpx.AsyncClient(timeout=HTTPX_TIMEOUT) as client:
            try:
                response = await client.get(EXTERNAL_ENDPOINT, params=params, headers=headers)
                return Response(
                    content=response.content,
                    status_code=response.status_code,
                    media_type=response.headers.get("content-type", "application/json"),
                    headers={"X-Request-ID": request_id}
                )
            except httpx.TimeoutException:
                logger.error(f"ReqID={request_id} - Timeout (attempt {attempt+1})")
                if attempt == max_retries:
                    raise HTTPException(status_code=504, detail="Gateway timeout dari partner API")
                await asyncio.sleep(0.5)
            except httpx.RequestError as e:
                logger.error(f"ReqID={request_id} - Request error: {str(e)} (attempt {attempt+1})")
                if attempt == max_retries:
                    raise HTTPException(status_code=502, detail=f"Error menghubungi partner API: {str(e)}")
                await asyncio.sleep(0.5)
    
    raise HTTPException(status_code=500, detail="Internal error")

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "stream-data-proxy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)