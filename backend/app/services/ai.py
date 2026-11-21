import time
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from ..config import AI_TIMEOUT_SECONDS, GEMINI_API_KEY, GEMINI_MODEL
from ..schemas import AnalysisResult


class AIAnalysisError(Exception):
    """Erro de análise com status HTTP adequado para a API."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class AIProvider(Protocol):
    def analyze(self, title: str, subject: str, content: str) -> AnalysisResult: ...


def build_prompt(title: str, subject: str, content: str) -> str:
    return (
        "Você é um avaliador de explicações segundo a Regra de Feynman. "
        "Avalie clareza, correção conceitual, simplicidade e ausência de jargões desnecessários.\n"
        f"Matéria: {subject}\nTópico: {title}\nExplicação do aluno:\n{content}\n\n"
        "Seja objetivo e específico. Responda em português do Brasil."
    )


class GeminiProvider:
    """Provider do Gemini (Google AI Studio) com saída estruturada via Pydantic."""

    def __init__(self) -> None:
        if not GEMINI_API_KEY:
            raise AIAnalysisError("GEMINI_API_KEY não configurada no servidor", 503)
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.config = types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=AnalysisResult,
            http_options=types.HttpOptions(timeout=int(AI_TIMEOUT_SECONDS * 1000)),
        )

    def analyze(self, title: str, subject: str, content: str) -> AnalysisResult:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self.client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=build_prompt(title, subject, content),
                    config=self.config,
                )
                result = response.parsed
                if not isinstance(result, AnalysisResult):
                    raise AIAnalysisError("O Gemini não retornou uma análise válida.", 502)
                return result
            except AIAnalysisError:
                raise
            except genai_errors.APIError as exc:
                if exc.code == 429:
                    raise AIAnalysisError(
                        "Limite de requisições do Gemini atingido. Tente novamente em instantes.",
                        429,
                    ) from exc
                if exc.code in {401, 403}:
                    raise AIAnalysisError(
                        "Credencial do Gemini inválida ou sem permissão.", 502
                    ) from exc
                if exc.code == 404:
                    raise AIAnalysisError(
                        "Modelo indisponível para esta chave. Ajuste GEMINI_MODEL no .env.",
                        502,
                    ) from exc
                # 5xx (especialmente 504) é transitório no tier gratuito.
                if exc.code in {500, 502, 503, 504} and attempt < 2:
                    last_error = exc
                    time.sleep(1 + attempt)
                    continue
                raise AIAnalysisError(f"Gemini retornou erro {exc.code}.", 502) from exc
            except Exception as exc:
                raise AIAnalysisError(f"Falha ao chamar o Gemini: {exc}"[:300], 502) from exc
        raise AIAnalysisError(
            f"Gemini indisponível após 3 tentativas: {last_error}"[:300], 502
        )


def get_provider() -> AIProvider:
    return GeminiProvider()
