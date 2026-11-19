import json
import re
from typing import Protocol

import httpx
from pydantic import BaseModel, Field

from ..config import (
    AI_MODE,
    AI_MODEL,
    AI_RELAY_TOKEN,
    AI_RELAY_URL,
    AI_TIMEOUT_SECONDS,
    LM_STUDIO_BASE_URL,
)


class AnalysisResult(BaseModel):
    score: float = Field(ge=0, le=10)
    strengths: str
    improvements: str
    recommendations: str


class AIProvider(Protocol):
    def analyze(self, title: str, subject: str, content: str) -> AnalysisResult: ...


def build_prompt(title: str, subject: str, content: str) -> str:
    return (
        "Você é um avaliador de explicações segundo a Regra de Feynman. "
        "Avalie clareza, correção conceitual, simplicidade e ausência de jargões desnecessários.\n"
        f"Matéria: {subject}\nTópico: {title}\nExplicação do aluno:\n{content}\n\n"
        "Responda somente com JSON válido no formato: "
        '{"score": número de 0 a 10, "strengths": "pontos fortes", '
        '"improvements": "pontos a melhorar", "recommendations": "como revisar"}'
    )


def parse_result(text: str) -> AnalysisResult:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    data = json.loads(cleaned)
    if isinstance(data, dict) and "choices" in data:
        data = json.loads(data["choices"][0]["message"]["content"])
    result = AnalysisResult(**data)
    result.score = round(max(0.0, min(10.0, result.score)), 1)
    return result


class LocalLMStudioProvider:
    def analyze(self, title: str, subject: str, content: str) -> AnalysisResult:
        response = httpx.post(
            f"{LM_STUDIO_BASE_URL.rstrip('/')}/chat/completions",
            json={
                "model": AI_MODEL,
                "messages": [{"role": "user", "content": build_prompt(title, subject, content)}],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
            timeout=AI_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return parse_result(response.json()["choices"][0]["message"]["content"])


class RelayProvider:
    def analyze(self, title: str, subject: str, content: str) -> AnalysisResult:
        response = httpx.post(
            AI_RELAY_URL,
            json={
                "title": title,
                "subject": subject,
                "content": content,
                "model": AI_MODEL,
            },
            headers={"Authorization": f"Bearer {AI_RELAY_TOKEN}"},
            timeout=AI_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return AnalysisResult(**response.json())


def get_provider() -> AIProvider:
    if AI_MODE == "relay":
        if not AI_RELAY_URL or not AI_RELAY_TOKEN:
            raise RuntimeError("AI_RELAY_URL e AI_RELAY_TOKEN são obrigatórios no modo relay")
        return RelayProvider()
    return LocalLMStudioProvider()
