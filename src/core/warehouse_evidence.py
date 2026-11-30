import os
from typing import Optional, Tuple
import uuid

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError
from src.core.logging import get_logger

logger = get_logger("warehouse_evidence")

MAX_EVIDENCE_BYTES = 5 * 1024 * 1024  # 5 MB per NFR-07
ALLOWED_EVIDENCE_SIGNATURES = {
    ".pdf": ("application/pdf", lambda b: b.startswith(b"%PDF-")),
    ".jpg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
}


def validate_evidence_payload(
    filename: Optional[str], content: Optional[bytes]
) -> Optional[Tuple[str, str, bytes]]:
    """Validate optional PDF/JPG/PNG evidence upload <= 5 MB with magic-byte check (NFR-07)."""
    if not filename or not filename.strip():
        return None
    safe_orig = os.path.basename(filename.strip())[:200]
    if not safe_orig:
        return None
    if content is None or len(content) == 0:
        raise BusinessRuleViolationError(
            "Tệp chứng từ đính kèm bị rỗng (0 byte) (NFR-07)."
        )
    if len(content) > MAX_EVIDENCE_BYTES:
        raise BusinessRuleViolationError(
            "Tệp chứng từ vượt quá dung lượng tối đa 5 MB (NFR-07)."
        )
    _, ext = os.path.splitext(safe_orig.lower())
    sig = ALLOWED_EVIDENCE_SIGNATURES.get(ext)
    if sig is None or not sig[1](content):
        raise BusinessRuleViolationError(
            "Định dạng hoặc chữ ký tệp chứng từ không hợp lệ; chỉ chấp nhận PDF, JPG, PNG tối đa 5 MB (NFR-07)."
        )
    return safe_orig, sig[0], content


def write_evidence_file(
    doc_code: str, orig_name: str, raw_bytes: bytes
) -> Tuple[str, str]:
    """Persist validated warehouse evidence file with UUID filename inside configured upload dir."""
    _, ext = os.path.splitext(orig_name.lower())
    upload_dir = settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)
    stored_name = f"{doc_code}_{uuid.uuid4().hex[:8]}{ext}"
    full_path = os.path.join(upload_dir, stored_name)
    with open(full_path, "wb") as handle:
        handle.write(raw_bytes)
    return stored_name, full_path


def safe_remove_file(full_path: Optional[str]) -> None:
    """Safely remove orphaned evidence file if present."""
    if not full_path:
        return
    try:
        if os.path.exists(full_path):
            os.remove(full_path)
    except OSError as exc:
        logger.warning("Could not remove warehouse evidence file %s: %s", full_path, exc)
