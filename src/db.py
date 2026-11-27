
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from config import settings

# Construir a URL de ligação de forma segura
DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=settings.user,
    password=settings.password,
    host=settings.host,
    port=settings.port,
    database=settings.database,
    query={"charset": "utf8mb4"},
)


# Criar o motor de ligação
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)


# Criar fábrica de sessões
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def testar_conexao() -> bool:
    """Testa a comunicacao com o servidor MySQL."""

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        print("[OK] Ligacao ao MySQL estabelecida.")
        return True

    except Exception as error:
        print(f"[ERRO] Nao foi possivel ligar ao MySQL: {error}")
        return False


def obter_sessao():
    """Disponibiliza uma sessao da base de dados."""

    session = SessionLocal()

    try:
        yield session
    finally:
        session.close()
