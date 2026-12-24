import asyncio
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.services import ai, parser


def test_pipeline(tmp_path,monkeypatch):
    async def summary(s,text,lang): return 'Конспект'
    async def speak(s,text,voice,path): path.write_bytes(b'ID3-test-audio')
    monkeypatch.setattr(ai,'summarize',summary); monkeypatch.setattr(ai,'speak',speak)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as c:
        assert c.get('/health').json()=={'status':'ok'}
        h=lambda: {'Authorization':'Bearer '+c.post('/api/v1/profiles').json()['token']}
        a,b=h(),h()
        assert c.get('/api/v1/articles').status_code==401
        assert c.post('/api/v1/articles',headers=a,json={'text':'','url':''}).status_code==422
        r=c.post('/api/v1/articles',headers=a,json={'text':'Текст для тестирования.'}); assert r.status_code==202,r.text
        id=r.json()['id']; url=f'/api/v1/articles/{id}'
        assert c.get(url,headers=a).json()['status']=='ready'
        assert c.get(url,headers=b).status_code==404
        assert c.get(url+'/audio',headers=b).status_code==404
        assert c.get(url+'/audio',headers=a).content==b'ID3-test-audio'
        assert c.patch(url,headers=a,json={'summary':'Правка'}).json()['summary']=='Правка'
        assert c.post(url+'/regenerate',headers=a,json={'voice':'flux-andrei-ru'}).status_code==202
        assert c.get(url,headers=a).json()['summary']=='Правка'
        p=c.post('/api/v1/playlists',headers=a,json={'name':'Мой'}).json()['id']
        assert c.put(f'/api/v1/playlists/{p}/items',headers=a,json={'article_ids':[id]}).json()['article_ids']==[id]
        assert c.get('/api/v1/playlists',headers=b).json()==[]
        assert c.delete(url,headers=a).status_code==204
        assert c.get('/api/v1/playlists',headers=a).json()[0]['article_ids']==[]


def test_parser_and_chunking():
    html='<html><body><nav>Меню</nav><article><h1>Заголовок</h1><p>Достаточно длинная статья для проверки работы парсера текста.</p></article><footer>Реклама</footer></body></html>'
    title,text=parser.extract_html(html)
    assert title=='Заголовок' and 'Реклама' not in text and 'Меню' not in text
    chunks=list(ai.split_text('а'*4000,1500)); assert ''.join(chunks)=='а'*4000 and max(map(len,chunks))<=1500
    try: asyncio.run(parser.validate_url('http://127.0.0.1'))
    except parser.ParseError: pass
    else: raise AssertionError('Local address accepted')


def test_failed_generation(tmp_path,monkeypatch):
    async def fail(*args): raise ai.AIError('Gemini: HTTP 429')
    monkeypatch.setattr(ai,'summarize',fail)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as c:
        h={'Authorization':'Bearer '+c.post('/api/v1/profiles').json()['token']}
        r=c.post('/api/v1/articles',headers=h,json={'text':'Test'})
        assert c.get('/api/v1/articles/'+r.json()['id'],headers=h).json()['status']=='failed'


def test_provider_requests_and_mp3(tmp_path,monkeypatch):
    import httpx, json, shutil, subprocess, pytest
    if not shutil.which('ffmpeg'): pytest.skip('FFmpeg not installed')
    source=tmp_path/'sample.mp3'
    subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','anullsrc=r=24000:cl=mono','-t','0.15','-c:a','libmp3lame',str(source)],check=True)
    mp3=source.read_bytes(); seen=[]
    def handler(req):
        seen.append(req)
        if req.url.host=='generativelanguage.googleapis.com':
            assert req.headers['x-goog-api-key']=='test-gemini'
            assert json.loads(req.content)['contents'][0]['parts'][0]['text']=='test'
            return httpx.Response(200,json={'candidates':[{'content':{'parts':[{'text':'Summary'}]}}]})
        assert req.url.path=='/v2/speak' and req.url.params['model']=='flux-olga-ru'
        assert req.headers['authorization']=='Token test-deepgram'
        assert len(json.loads(req.content)['text'])<=100
        return httpx.Response(200,content=mp3,headers={'content-type':'audio/mpeg'})
    original=httpx.AsyncClient
    monkeypatch.setattr(ai.httpx,'AsyncClient',lambda **kw: original(transport=httpx.MockTransport(handler),**kw))
    settings=Settings(data_dir=tmp_path,gemini_api_key='test-gemini',deepgram_api_key='test-deepgram',tts_chunk_size=100)
    async def run():
        assert await ai.summarize(settings,'test','en')=='Summary'
        await ai.speak(settings,'а'*250,'flux-olga-ru',tmp_path/'merged.mp3')
    asyncio.run(run())
    assert len(seen)==4 and (tmp_path/'merged.mp3').stat().st_size>0
    subprocess.run(['ffmpeg','-v','error','-i',str(tmp_path/'merged.mp3'),'-f','null','-'],check=True)
