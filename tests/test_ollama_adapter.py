import json

from app.extraction import extract
from app.schema import ExtractionRequest


PNG_DATA_URL = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "WQAAAABJRU5ErkJggg=="
)


def test_ollama_uses_local_openai_compatible_vision_endpoint(monkeypatch):
    monkeypatch.setenv("EXTRACTION_PROVIDER", "ollama")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "gemma4:12b-mlx")
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            body = {
                "choices": [{"message": {"content": '{"trades": [], "no_trade_reason": "No agreement."}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
            return json.dumps(body).encode()

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["authorization"] = request.get_header("Authorization")
        captured["body"] = json.loads(request.data.decode())
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("app.extraction.urllib.request.urlopen", fake_urlopen)
    result = extract(ExtractionRequest(image_data_url=PNG_DATA_URL))

    assert result.provider == "ollama"
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"
    assert captured["authorization"] is None
    image_part = captured["body"]["messages"][1]["content"][1]
    assert image_part == {"type": "image_url", "image_url": PNG_DATA_URL}
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert result.provider_metrics["input_tokens"] == 10
