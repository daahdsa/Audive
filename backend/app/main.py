import asyncio
import hashlib
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Header
from fastapi.responses import FileResponse
from sqlalchemy import select, update, delete
from .config import Settings
from .db import Base, Profile, Article, Playlist, PlaylistItem, make_db
from .schemas import Generate, EditArticle, VoiceChoice, PlaylistName, PlaylistOrder
from .services import parser, ai

log = logging.getLogger('audive')

def uuid(): return str(uuid4())
def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def article_json(a, full=True):
    result = {k:getattr(a,k) for k in ('id','title','source_url','summary_language','voice','status','error','created_at','updated_at')}
    result['audio_url'] = f'/api/v1/articles/{a.id}/audio' if a.audio_name else None
    if full: result.update(text=a.text,summary=a.summary)
    return result

def create_app(settings=None):
    s = settings or Settings()
    engine, Session = make_db(s)
    audio_dir=s.data_dir/'audio'
    preview_dir=s.data_dir/'previews'
    audio_dir.mkdir(exist_ok=True); preview_dir.mkdir(exist_ok=True)
    generation_lock=asyncio.Semaphore(2)
    preview_lock=asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        with Session.begin() as db:
            db.execute(update(Article).where(Article.status=='processing').values(status='failed',error='Обработка прервана. Повторите попытку.'))
        yield
        engine.dispose()

    app = FastAPI(title='Audive API',version='0.1.0',lifespan=lifespan)
    app.state.settings=s

    def profile(authorization: Annotated[str | None, Header()] = None):
        if not authorization or not authorization.startswith('Bearer ') or len(authorization)>200:
            raise HTTPException(401,'Не удалось открыть библиотеку.')
        with Session() as db:
            p=db.scalar(select(Profile).where(Profile.token_hash==digest(authorization[7:])))
            if not p: raise HTTPException(401,'Не удалось открыть библиотеку.')
            return p.id
    Owner=Annotated[str, Depends(profile)]

    def article(db, id, owner):
        a=db.get(Article,id)
        if not a or a.profile_id!=owner: raise HTTPException(404,'Запись не найдена.')
        return a

    def playlist(db,id,owner):
        p=db.get(Playlist,id)
        if not p or p.profile_id!=owner: raise HTTPException(404,'Плейлист не найден.')
        return p

    def voice_id(voice):
        v=voice or s.deepgram_default_voice
        if v not in ai.VOICE_IDS: raise HTTPException(422,'Этот голос недоступен.')
        return v

    async def process(id, redo=False):
        async with generation_lock:
            filename=f'{id}-{uuid()}.mp3'
            target=audio_dir/filename
            try:
                with Session() as db:
                    a=db.get(Article,id)
                    if not a: return
                    text, url, lang, voice, title, old_audio, summary = a.text,a.source_url,a.summary_language,a.voice,a.title,a.audio_name,a.summary
                if not text and url:
                    extracted_title,text=await parser.fetch_article(url)
                    if title=='Новая статья': title=extracted_title
                if not text.strip() or len(text)>s.max_text_length:
                    raise ValueError(f'Текст пустой или превышает {s.max_text_length} символов.')
                with Session.begin() as db:
                    a=db.get(Article,id); a.text=text; a.title=title
                # При повторной озвучке сохранённый/отредактированный конспект не меняем.
                if not redo or not summary:
                    summary=await ai.summarize(s,text,lang)
                    with Session.begin() as db: db.get(Article,id).summary=summary
                await ai.speak(s,text,voice,target)
                with Session.begin() as db:
                    a=db.get(Article,id); a.audio_name=filename; a.status='ready'; a.error=None
                if old_audio:
                    try: (audio_dir/old_audio).unlink(missing_ok=True)
                    except OSError: log.warning('Не удалось удалить старый аудиофайл %s',id)
            except Exception as e:
                target.unlink(missing_ok=True)
                # Не записываем traceback HTTP-клиента: он может содержать чувствительные данные.
                log.warning('Обработка %s: %s', id, str(e) if isinstance(e,(ai.AIError,parser.ParseError)) else type(e).__name__)
                with Session.begin() as db:
                    a=db.get(Article,id)
                    if a:
                        a.status='failed'; a.error=str(e) if isinstance(e,(parser.ParseError,ValueError)) else 'Не удалось обработать запись. Попробуйте ещё раз.'

    @app.get('/health')
    def health(): return {'status':'ok'}

    @app.post('/api/v1/profiles',status_code=201)
    def create_profile():
        token=secrets.token_urlsafe(32); id=uuid()
        with Session.begin() as db: db.add(Profile(id=id,token_hash=digest(token)))
        return {'profile_id':id,'token':token}

    @app.get('/api/v1/voices')
    def voices(owner: Owner): return ai.VOICES

    @app.get('/api/v1/voices/{voice}/preview')
    async def preview(voice: str, owner: Owner):
        v=voice_id(voice); dest=preview_dir/f'{v}.mp3'
        async with preview_lock:
            if not dest.exists():
                try: await ai.speak(s,'Привет! Это пример моего голоса. Приятного прослушивания.' if v.endswith('-ru') else 'Hello! This is a sample of my voice. Enjoy listening.',v,dest)
                except Exception as e:
                    log.warning('Предпрослушивание: %s',str(e) if isinstance(e,ai.AIError) else type(e).__name__)
                    raise HTTPException(502,'Не удалось воспроизвести образец.') from None
        return FileResponse(dest,media_type='audio/mpeg')

    @app.post('/api/v1/articles',status_code=202)
    def generate(body: Generate, tasks: BackgroundTasks, owner: Owner):
        v=voice_id(body.voice); text=(body.text or '').strip(); url=(body.url or '').strip() or None
        if len(text)>s.max_text_length: raise HTTPException(422,'Текст слишком длинный.')
        title=(body.title or '').strip() or (text.splitlines()[0][:80] if text else 'Новая статья')
        with Session.begin() as db:
            a=Article(id=uuid(),profile_id=owner,title=title,text=text,source_url=url,summary_language=body.summary_language,voice=v,status='processing')
            db.add(a); db.flush(); result=article_json(a); id=a.id
        tasks.add_task(process,id)
        return result

    @app.get('/api/v1/articles')
    def library(owner: Owner):
        with Session() as db:
            return [article_json(a) for a in db.scalars(select(Article).where(Article.profile_id==owner).order_by(Article.created_at.desc()))]

    @app.get('/api/v1/articles/{id}')
    def get_article(id: str, owner: Owner):
        with Session() as db: return article_json(article(db,id,owner))

    @app.patch('/api/v1/articles/{id}')
    def edit(id: str, body: EditArticle, owner: Owner):
        with Session.begin() as db:
            a=article(db,id,owner)
            if a.status=='processing': raise HTTPException(409,'Запись ещё обрабатывается.')
            if body.title is not None:
                if not body.title.strip(): raise HTTPException(422,'Название не должно быть пустым.')
                a.title=body.title.strip()
            if body.summary is not None: a.summary=body.summary
            db.flush(); return article_json(a)

    @app.post('/api/v1/articles/{id}/regenerate',status_code=202)
    def regenerate(id: str, body: VoiceChoice, tasks: BackgroundTasks, owner: Owner):
        v=voice_id(body.voice)
        with Session.begin() as db:
            a=article(db,id,owner)
            if a.status=='processing': raise HTTPException(409,'Запись уже обрабатывается.')
            # Atomic conditional update protects against double submission.
            result=db.execute(update(Article).where(Article.id==id,Article.status!='processing').values(status='processing',voice=v,error=None))
            if not result.rowcount: raise HTTPException(409,'Запись уже обрабатывается.')
            db.refresh(a); result=article_json(a)
        tasks.add_task(process,id,True)
        return result

    @app.get('/api/v1/articles/{id}/audio')
    def audio(id: str, owner: Owner):
        with Session() as db:
            a=article(db,id,owner)
            if not a.audio_name or not (audio_dir/a.audio_name).is_file(): raise HTTPException(404,'Аудио пока недоступно.')
            return FileResponse(audio_dir/a.audio_name,media_type='audio/mpeg',filename=f'{a.id}.mp3',content_disposition_type='inline')

    @app.delete('/api/v1/articles/{id}',status_code=204)
    def remove(id: str, owner: Owner):
        with Session.begin() as db:
            a=article(db,id,owner)
            if a.status=='processing': raise HTTPException(409,'Запись ещё обрабатывается.')
            filename=a.audio_name; db.delete(a)
        if filename:
            try: (audio_dir/filename).unlink(missing_ok=True)
            except OSError: log.warning('Не удалось удалить аудиофайл %s',id)

    def playlist_json(db,p):
        ids=list(db.scalars(select(PlaylistItem.article_id).where(PlaylistItem.playlist_id==p.id).order_by(PlaylistItem.position)))
        return {'id':p.id,'name':p.name,'created_at':p.created_at,'article_ids':ids}

    @app.get('/api/v1/playlists')
    def playlists(owner: Owner):
        with Session() as db: return [playlist_json(db,p) for p in db.scalars(select(Playlist).where(Playlist.profile_id==owner).order_by(Playlist.created_at.desc()))]

    @app.post('/api/v1/playlists',status_code=201)
    def new_playlist(body: PlaylistName,owner: Owner):
        if not body.name.strip(): raise HTTPException(422,'Название не должно быть пустым.')
        with Session.begin() as db:
            p=Playlist(id=uuid(),profile_id=owner,name=body.name.strip()); db.add(p); db.flush(); return playlist_json(db,p)

    @app.patch('/api/v1/playlists/{id}')
    def rename_playlist(id: str,body: PlaylistName,owner: Owner):
        if not body.name.strip(): raise HTTPException(422,'Название не должно быть пустым.')
        with Session.begin() as db:
            p=playlist(db,id,owner); p.name=body.name.strip(); return playlist_json(db,p)

    @app.put('/api/v1/playlists/{id}/items')
    def set_items(id: str,body: PlaylistOrder,owner: Owner):
        ids=body.article_ids
        if len(set(ids))!=len(ids): raise HTTPException(422,'Записи не должны повторяться.')
        with Session.begin() as db:
            p=playlist(db,id,owner)
            for aid in ids: article(db,aid,owner)
            db.execute(delete(PlaylistItem).where(PlaylistItem.playlist_id==id))
            db.add_all([PlaylistItem(playlist_id=id,article_id=aid,position=i) for i,aid in enumerate(ids)])
            db.flush(); return playlist_json(db,p)

    @app.delete('/api/v1/playlists/{id}',status_code=204)
    def delete_playlist(id: str,owner: Owner):
        with Session.begin() as db: db.delete(playlist(db,id,owner))

    return app

app=create_app()
