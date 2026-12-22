import json
import subprocess

import pytest

from app.services.seo_ai import (
    DraftInput,
    SeoDraftError,
    generate_draft,
    parse_input,
    parse_response,
    provider_body,
)


def test_parse_input_and_provider_data_boundary() -> None:
    raw = b'{"product_id":"555","language":"en","facts":"6 ml","consent":true}'
    value = parse_input(raw)
    payload = json.loads(provider_body("Oud", value.facts, value.language))
    assert json.loads(payload["messages"][1]["content"]) == {
        "product_name": "Oud",
        "facts": "6 ml",
        "language": "en",
    }
    assert "555" not in payload["messages"][1]["content"]
    assert payload["response_format"]["json_schema"]["strict"] is True
    for invalid in (
        raw.replace(b"true", b"1"),
        raw.replace(b'"555"', b'"not-an-id"'),
        raw.replace(b'"6 ml"', b'"<script>"'),
        raw.replace(b'"facts":', b'"facts":"x","facts":'),
        raw.replace(b'"6 ml"', b'"' + b"a" * 601 + b'"'),
    ):
        with pytest.raises(SeoDraftError):
            parse_input(invalid)


def completion(content: str, finish_reason: str = "stop") -> bytes:
    return json.dumps(
        {
            "choices": [
                {
                    "finish_reason": finish_reason,
                    "message": {"role": "assistant", "content": content},
                }
            ]
        }
    ).encode()


def test_provider_output_is_bounded_and_plain_text() -> None:
    valid = json.dumps(
        {"title": "Oud", "meta_description": "6 ml", "description": "Oud"}
    )
    assert parse_response(completion(valid)).title == "Oud"
    for invalid in (
        completion(valid, "length"),
        completion(valid.replace("Oud", "<script>")),
        completion(valid.replace('"title":', '"title":"duplicate","title":')),
        completion(valid.replace('"title":', '"unexpected":')),
        completion(valid.replace("Oud", "x" * 201)),
        b"x" * 65537,
    ):
        with pytest.raises(SeoDraftError):
            parse_response(invalid)


def test_subprocess_timeout_redacts_provider_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert "synthetic-key" not in str(args)
        assert "synthetic-key" not in str(kwargs["env"])
        raise subprocess.TimeoutExpired(
            "worker", 12, output=b"private provider response"
        )

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(SeoDraftError, match="Draft provider unavailable") as error:
        generate_draft("synthetic-key", "Oud", DraftInput("555", "en", "6 ml"))
    assert "private" not in str(error.value)
