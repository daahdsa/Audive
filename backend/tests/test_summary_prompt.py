import asyncio
import json

import httpx
import pytest

from app.config import Settings
from app.services import ai


@pytest.mark.parametrize('language, expected', [('ru', 'русском'), ('en', 'английском')])
def test_plain_summary_prompt(tmp_path, monkeypatch, language, expected):
    def respond(request):
        body = json.loads(request.content)
        prompt = body['systemInstruction']['parts'][0]['text']
        assert expected in prompt
        assert 'краткий связный пересказ' in prompt
        assert 'Не используй заголовки, списки, Markdown' in prompt
        assert 'Верни только сам пересказ обычным текстом' in prompt
        assert body['contents'][0]['parts'][0]['text'] == 'Текст статьи.'
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [
            {'text': 'Краткий пересказ.'},
        ]}}]})

    original = httpx.AsyncClient
    monkeypatch.setattr(ai.httpx, 'AsyncClient', lambda **kw: original(
        transport=httpx.MockTransport(respond), **kw))
    settings = Settings(data_dir=tmp_path, gemini_api_key='test')
    assert asyncio.run(ai.summarize(settings, 'Текст статьи.', language)) == 'Краткий пересказ.'
