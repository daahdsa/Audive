from datetime import datetime, timezone
from sqlalchemy import String, Text, ForeignKey, Integer, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

def now():
    return datetime.now(timezone.utc).isoformat()

class Base(DeclarativeBase): pass

class Profile(Base):
    __tablename__ = 'profiles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

class Article(Base):
    __tablename__ = 'articles'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey('profiles.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, default='')
    summary: Mapped[str] = mapped_column(Text, default='')
    summary_language: Mapped[str] = mapped_column(String(2))
    voice: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default='processing')
    error: Mapped[str | None] = mapped_column(Text)
    audio_name: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(40), default=now)
    updated_at: Mapped[str] = mapped_column(String(40), default=now, onupdate=now)

class Playlist(Base):
    __tablename__ = 'playlists'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey('profiles.id'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(40), default=now)

class PlaylistItem(Base):
    __tablename__ = 'playlist_items'
    playlist_id: Mapped[str] = mapped_column(ForeignKey('playlists.id', ondelete='CASCADE'), primary_key=True)
    article_id: Mapped[str] = mapped_column(ForeignKey('articles.id', ondelete='CASCADE'), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)

def make_db(settings):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine('sqlite:///' + str(settings.data_dir / 'audive.db'), connect_args={'check_same_thread': False, 'timeout': 15})
    @event.listens_for(engine, 'connect')
    def init_sqlite(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
    return engine, sessionmaker(engine, expire_on_commit=False)
