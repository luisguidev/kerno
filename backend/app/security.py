import hashlib
import json
import logging
from typing import Any, Optional

from fastapi import Request

from .config import TRUST_PROXY

logger = logging.getLogger("kerno.security")
_SENSITIVE = {"password", "token", "authorization", "cookie", "api_key"}


def request_id(request: Optional[Request]) -> str:
    if request is None:
        return "-"
    return str(getattr(request.state, "request_id", "-"))


def security_log(event: str, *, request: Optional[Request] = None, **fields: Any) -> None:
    """Registra eventos de segurança em JSON, sem credenciais nem tokens."""
    payload = {"event": event, "request_id": request_id(request)}
    payload.update(
        {key: value for key, value in fields.items() if key.lower() not in _SENSITIVE}
    )
    logger.info(json.dumps(payload, ensure_ascii=False, default=str))


def client_ip_hash(request: Request) -> str:
    """Identificador de rede para rate limit, sem guardar o IP em texto."""
    address = request.client.host if request.client else "unknown"
    if TRUST_PROXY:
        # A Vercel define x-vercel-forwarded-for; nesse header o primeiro valor é o cliente.
        vercel_ip = request.headers.get("x-vercel-forwarded-for")
        forwarded = request.headers.get("x-forwarded-for")
        if vercel_ip:
            address = vercel_ip.split(",", 1)[0].strip()
        elif forwarded:
            # No x-forwarded-for genérico, o último valor é inserido pelo proxy confiável.
            address = forwarded.split(",")[-1].strip()
    return hashlib.sha256(address.encode("utf-8")).hexdigest()[:32]
