from typing import Literal
from pydantic import BaseModel, Field, model_validator

class Generate(BaseModel):
    text: str | None = Field(None,max_length=100000)
    url: str | None = Field(None,max_length=2048)
    title: str | None = Field(None,max_length=200)
    voice: str | None = Field(None,max_length=80)
    summary_language: Literal['ru','en']='ru'
    @model_validator(mode='after')
    def check_source(self):
        if bool(self.text and self.text.strip()) == bool(self.url and self.url.strip()):
            raise ValueError('Укажите либо текст, либо ссылку.')
        return self

class EditArticle(BaseModel):
    title: str | None = Field(None,min_length=1,max_length=200)
    summary: str | None = Field(None,max_length=50000)

class VoiceChoice(BaseModel):
    voice: str = Field(max_length=80)

class PlaylistName(BaseModel):
    name: str = Field(min_length=1,max_length=100)

class PlaylistOrder(BaseModel):
    article_ids: list[str] = Field(max_length=500)
