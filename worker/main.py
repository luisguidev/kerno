import logging
import os
import time
from typing import Optional

import httpx

from app.config import AI_MODEL, AI_WORKER_POLL_SECONDS, AI_WORKER_TOKEN
from app.schemas import AnalysisResult
from app.services.ai import LocalLMStudioProvider

APP_URL = os.getenv("KERNO_APP_URL", "").rstrip("/")


def auth_headers() -> dict:
    return {"Authorization": f"Bearer {AI_WORKER_TOKEN}"}


def is_transient(exc: Exception) -> bool:
    if isinstance(exc, httpx.TimeoutException):
        return True
    if isinstance(exc, httpx.RequestError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500 or exc.response.status_code == 429
    return False


def analyze_with_retry(
    provider: LocalLMStudioProvider, claim: dict
) -> tuple[Optional[AnalysisResult], Optional[Exception]]:
    error: Optional[Exception] = None
    for attempt in range(2):
        try:
            result = provider.analyze(
                title=claim["title"],
                subject=claim["subject"],
                content=claim["content"],
            )
            return result, None
        except Exception as exc:
            error = exc
            if attempt == 0:
                time.sleep(2)
    return None, error


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not APP_URL:
        raise RuntimeError("KERNO_APP_URL é obrigatório")
    if not AI_WORKER_TOKEN:
        raise RuntimeError("AI_WORKER_TOKEN é obrigatório")

    provider = LocalLMStudioProvider()
    logging.info("worker iniciado para %s com modelo %s", APP_URL, AI_MODEL)

    with httpx.Client() as client:
        while True:
            try:
                response = client.get(
                    f"{APP_URL}/api/ai/worker/claim",
                    headers=auth_headers(),
                    timeout=15,
                )
                response.raise_for_status()
                claim = response.json()
                if not claim.get("job_id"):
                    time.sleep(AI_WORKER_POLL_SECONDS)
                    continue

                job_id = claim["job_id"]
                logging.info("job %s reivindicado", job_id)
                result, error = analyze_with_retry(provider, claim)
                if result is not None:
                    client.post(
                        f"{APP_URL}/api/ai/worker/{job_id}/result",
                        headers=auth_headers(),
                        json=result.model_dump(),
                        timeout=15,
                    ).raise_for_status()
                    logging.info("job %s concluído", job_id)
                    continue

                requeue = is_transient(error) if error else False
                client.post(
                    f"{APP_URL}/api/ai/worker/{job_id}/fail",
                    headers=auth_headers(),
                    json={"error": str(error)[:1000], "requeue": requeue},
                    timeout=15,
                ).raise_for_status()
                logging.warning(
                    "job %s falhou (%s)", job_id, "requeued" if requeue else "error"
                )
                if requeue:
                    time.sleep(max(10.0, AI_WORKER_POLL_SECONDS * 5))
            except KeyboardInterrupt:
                logging.info("worker encerrado")
                return
            except Exception as exc:
                logging.error("falha no ciclo do worker: %s", exc)
                time.sleep(AI_WORKER_POLL_SECONDS)


if __name__ == "__main__":
    main()
