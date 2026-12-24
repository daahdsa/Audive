"""Explicit paid/quota-consuming smoke test; does not run on server startup."""
import asyncio
from app.config import Settings
from app.services.ai import summarize, speak, AIError

async def main():
    s=Settings()
    if not s.gemini_api_key.get_secret_value() or not s.deepgram_api_key.get_secret_value():
        print('Fill GEMINI_API_KEY and DEEPGRAM_API_KEY in backend/.env first.'); return 1
    text='Audive превращает статьи в аудио. Приложение также создаёт краткие конспекты и позволяет слушать скачанные записи без интернета.'
    failed=False
    try:
        print('Gemini:', await summarize(s,text,'ru'))
    except Exception as e:
        print('Gemini error:', str(e) if isinstance(e,AIError) else type(e).__name__); failed=True
    try:
        dest=s.data_dir/'api-test.mp3'
        await speak(s,text,s.deepgram_default_voice,dest)
        print('Deepgram audio:',dest, dest.stat().st_size,'bytes')
    except Exception as e:
        print('Deepgram error:',str(e) if isinstance(e,AIError) else type(e).__name__); failed=True
    return int(failed)

if __name__=='__main__':
    raise SystemExit(asyncio.run(main()))
