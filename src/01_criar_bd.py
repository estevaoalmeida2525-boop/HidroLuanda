
import re
from pathlib import Path

import pymysql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from config import BASE_DIR, settings


def criar_base_dados() -> None:
    """Cria a base de dados MySQL, caso ainda nao exista."""

    # Validar o nome para evitar problemas com identificadores SQL
    if not re.fullmatch(r"[A-Za-z0-9_]+", settings.database):
        raise ValueError("Nome da base de dados invalido.")

    connection = pymysql.connect(
        host=settings.host,
        port=settings.port,
        user=settings.user,
        password=settings.password,
        charset="utf8mb4",
        autocommit=True,
    )

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                CREATE DATABASE IF NOT EXISTS `{settings.database}`
                CHARACTER SET utf8mb4
                COLLATE utf8mb4_unicode_ci
                """
            )

        print(f"[OK] Base de dados '{settings.database}' verificada.")

    finally:
        connection.close()


def executar_schema() -> None:
    """Executa os comandos SQL do ficheiro schema.sql."""

    schema_path = BASE_DIR / "sql" / "schema.sql"

    if not schema_path.exists():
        raise FileNotFoundError(
            f"Ficheiro SQL nao encontrado: {schema_path}"
        )

    # Ler o ficheiro, incluindo a possibilidade de BOM UTF-8
    sql_content = schema_path.read_text(encoding="utf-8-sig")

    # Remover comentarios SQL de linha
    sql_content = re.sub(
        r"^\s*--.*$",
        "",
        sql_content,
        flags=re.MULTILINE,
    )

    # Separar os comandos pelo ponto e virgula
    statements = [
        statement.strip()
        for statement in sql_content.split(";")
        if statement.strip()
    ]

    database_url = URL.create(
        drivername="mysql+pymysql",
        username=settings.user,
        password=settings.password,
        host=settings.host,
        port=settings.port,
        database=settings.database,
        query={"charset": "utf8mb4"},
    )

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        with engine.begin() as connection:
            for statement in statements:

                # A base de dados ja foi selecionada na ligacao.
                if re.match(r"^\s*USE\s+", statement, re.IGNORECASE):
                    continue

                connection.exec_driver_sql(statement)

        print(f"[OK] {len(statements)} comandos SQL processados.")

    finally:
        engine.dispose()


def verificar_tabelas() -> None:
    """Lista as tabelas existentes na base de dados."""

    database_url = URL.create(
        drivername="mysql+pymysql",
        username=settings.user,
        password=settings.password,
        host=settings.host,
        port=settings.port,
        database=settings.database,
        query={"charset": "utf8mb4"},
    )

    engine = create_engine(database_url)

    try:
        with engine.connect() as connection:
            result = connection.execute(text("SHOW TABLES"))
            tabelas = [row[0] for row in result.fetchall()]

        print("\n===== TABELAS DA BASE DE DADOS =====")

        for tabela in tabelas:
            print(f"[OK] {tabela}")

        print(f"\nTotal de tabelas encontradas: {len(tabelas)}")

        esperadas = {
            "celulas",
            "rede_drenagem",
            "limiares_chuva",
            "previsao_chuva",
            "risco_diario",
        }

        em_falta = esperadas - set(tabelas)

        if em_falta:
            raise RuntimeError(
                "Tabelas em falta: " + ", ".join(sorted(em_falta))
            )

        print("[OK] Todas as cinco tabelas foram verificadas.")

    finally:
        engine.dispose()


def main() -> None:
    print("========================================")
    print(" SISTEMA DE INUNDACOES - LUANDA")
    print(" CRIACAO DA BASE DE DADOS")
    print("========================================\n")

    criar_base_dados()
    executar_schema()
    verificar_tabelas()

    print("\n[SUCESSO] Base de dados preparada.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\n[ERRO] {error}")
        raise
