from pathlib import Path
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / '.env', extra='ignore')
    host: str = '0.0.0.0'
    port: int = Field(8000, ge=1, le=65535)
    data_dir: Path = Path('./data')
    gemini_api_key: SecretStr = SecretStr('')
    gemini_model: str = 'gemini-3.5-flash-lite'
    deepgram_api_key: SecretStr = SecretStr('')
    deepgram_default_voice: str = 'flux-olga-ru'
    request_timeout: int = Field(90, ge=5, le=300)
    max_text_length: int = Field(50000, ge=100, le=100000)
    tts_chunk_size: int = Field(1500, ge=100, le=2000)
    ffmpeg_bin: str = 'ffmpeg'
    log_level: str = 'INFO'

    def model_post_init(self, __context):
        if not self.data_dir.is_absolute():
            self.data_dir = (Path(__file__).resolve().parents[1] / self.data_dir).resolve()
