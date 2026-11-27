
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Caminho da raiz do projecto
BASE_DIR = Path(__file__).resolve().parents[1]

# Carregar variáveis do ficheiro .env
ENV_FILE = BASE_DIR / ".env"

load_dotenv(
    dotenv_path=ENV_FILE,
    encoding="utf-8-sig"
)


@dataclass(frozen=True)
class Settings:
    """Configurações centrais da aplicação."""

    host: str
    port: int
    user: str
    password: str
    database: str


def load_settings() -> Settings:
    """Carrega e valida as configurações do MySQL."""

    required_variables = ["HOST", "USER", "DATABASE"]

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise ValueError(
            "Variáveis obrigatórias ausentes no ficheiro .env: "
            + ", ".join(missing_variables)
        )

    try:
        port = int(os.getenv("PORT", "3306"))
    except ValueError as exc:
        raise ValueError("PORT deve ser um número inteiro.") from exc

    if not 1 <= port <= 65535:
        raise ValueError("PORT deve estar entre 1 e 65535.")

    return Settings(
        host=os.getenv("HOST", "localhost"),
        port=port,
        user=os.getenv("USER", "root"),
        password=os.getenv("PASSWORD", ""),
        database=os.getenv("DATABASE", "inundacoes_luanda"),
    )


# Configuração disponível para os outros módulos
settings = load_settings()
