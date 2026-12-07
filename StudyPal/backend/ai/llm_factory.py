import os
import requests
from requests import HTTPError

from ..core.config import settings


class LLMUnavailable(RuntimeError):
    pass


def _api_key(name: str) -> str:
    return os.getenv(name, "") or getattr(settings, name.lower(), "")


def generate_answer(provider: str, model: str, temperature: float, max_tokens: int,
                    question: str, context: str, history: list[dict]) -> str:
    history_text = "\n".join(
        f"Student: {item['question']}\nAssistant: {item['answer']}" for item in history[-6:]
    )
    system = (
        "You are StudyPal, a friendly academic study assistant. Answer only from the provided "
        "study material context. If the context does not contain the answer, clearly say that "
        "the information is unavailable in the uploaded documents. Use simple student-friendly "
        "language. Cite sources using the exact [Source: ...] labels in the context. Never "
        "invent page numbers or other citation details."
    )
    prompt = f"{system}\n\nCONTEXT:\n{context}\n\nCONVERSATION:\n{history_text}\n\nQUESTION:\n{question}"

    try:
        if provider == "groq":
            api_key = os.getenv("GROQ_API_KEY", "") or settings.groq_api_key
            if not api_key:
                raise LLMUnavailable("Groq API key is not configured.")
            response = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                      "temperature": temperature, "max_tokens": max_tokens},
                timeout=60,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY", "") or settings.openai_api_key
            if not api_key:
                raise LLMUnavailable("OpenAI API key is not configured.")
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                      "temperature": temperature, "max_tokens": max_tokens},
                timeout=60,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

        if provider == "ollama":
            response = requests.post(
                f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False,
                      "options": {"temperature": temperature, "num_predict": max_tokens}},
                timeout=120,
            )
            response.raise_for_status()
            return response.json()["response"]
        raise LLMUnavailable(f"Unknown AI provider: {provider}")
    except HTTPError as exc:
        response = exc.response
        if response is not None and provider == "ollama":
            try:
                detail = response.json().get("error")
            except ValueError:
                detail = None
            if detail:
                raise LLMUnavailable(f"Ollama: {detail}") from exc
        raise LLMUnavailable(f"{provider.capitalize()} request failed: {exc}") from exc
    except requests.RequestException as exc:
        raise LLMUnavailable(f"{provider.capitalize()} is unavailable: {exc}") from exc
