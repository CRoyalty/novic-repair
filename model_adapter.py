"""Provider specific transport. No API key is saved in result records."""

import json
import os
import re
import time
import urllib.error
import urllib.request

from workflow import UserInputError

PROVIDERS = {
    "openai": {"label": "OpenAI GPT models", "env": "OPENAI_API_KEY"},
    "anthropic": {"label": "Anthropic Claude models", "env": "ANTHROPIC_API_KEY"},
    "gemini": {"label": "Google Gemini models", "env": "GEMINI_API_KEY"},
}


class ProviderError(RuntimeError):
    pass


def configured_key(provider, session_keys=None):
    if provider not in PROVIDERS:
        raise UserInputError("Choose OpenAI, Anthropic, or Gemini.")
    return (session_keys or {}).get(provider) or os.environ.get(PROVIDERS[provider]["env"])


def prepare_request(provider, model, messages, key):
    if provider not in PROVIDERS:
        raise UserInputError("Unknown LLM provider.")
    if not model or not re.fullmatch(r"[A-Za-z0-9._:-]{1,160}", model):
        raise UserInputError("Enter the exact model ID from your provider account.")
    if not key:
        raise ProviderError("Connect a model first, or use Copy prompt without an API key.")
    headers = {"Content-Type": "application/json"}
    system, user = messages[0]["content"], messages[1]["content"]
    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = "Bearer " + key
        payload = dict(model=model, messages=messages, max_completion_tokens=2048,
                       response_format={"type": "json_object"})
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        payload = dict(model=model, max_tokens=2048, system=system,
                       messages=[{"role": "user", "content": user}])
    else:
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"
        headers["x-goog-api-key"] = key
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 2048, "responseMimeType": "application/json"},
        }
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    excluded = ["messages", "system", "contents", "systemInstruction"]
    settings = {name: value for name, value in payload.items() if name not in excluded}
    return request, settings


def unpack_response(provider, raw):
    if provider == "openai":
        choices = raw.get("choices", [])
        if not choices:
            raise ProviderError("The provider returned no response choices.")
        text = choices[0].get("message", {}).get("content")
        model, stop, usage = raw.get("model"), choices[0].get("finish_reason"), raw.get("usage")
    elif provider == "anthropic":
        text = "".join(x.get("text", "") for x in raw.get("content", []) if x.get("type") == "text")
        model, stop, usage = raw.get("model"), raw.get("stop_reason"), raw.get("usage")
    else:
        candidates = raw.get("candidates", [])
        if not candidates:
            raise ProviderError("Gemini returned no candidate; the response may have been blocked.")
        text = "".join(x.get("text", "") for x in candidates[0].get("content", {}).get("parts", []))
        model, stop, usage = raw.get("modelVersion"), candidates[0].get("finishReason"), raw.get("usageMetadata")
    if not isinstance(text, str) or not text.strip():
        raise ProviderError("The model returned no text. Check its ID and output settings.")
    return text, dict(returned_model=model, finish_reason=stop, usage=usage,
                      response_id=raw.get("id") or raw.get("responseId"))


def generate(provider, model, messages, session_keys=None):
    request, settings = prepare_request(provider, model, messages, configured_key(provider, session_keys))
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = json.loads(response.read(1_000_001))
    except urllib.error.HTTPError as exc:
        hints = {400: "Check model parameters.", 401: "Check your API key.",
                 403: "Check account permissions.", 404: "Check the exact model ID.",
                 429: "Check quota or try again later."}
        raise ProviderError(f"Provider HTTP {exc.code}. " + hints.get(exc.code, "Try again later.")) from None
    except (urllib.error.URLError, TimeoutError):
        raise ProviderError("Could not reach the model provider. Check the internet connection.") from None
    text, metadata = unpack_response(provider, raw)
    metadata.update(provider=provider, requested_model=model, settings=settings,
                    latency_seconds=round(time.perf_counter() - started, 4), raw_output=text)
    return text, metadata
