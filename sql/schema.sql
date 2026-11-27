
-- ============================================================
-- SISTEMA DE DETECCAO E PREVISAO DE INUNDACOES - LUANDA
-- Esquema inicial da base de dados
-- MySQL 8+
-- ============================================================

USE inundacoes_luanda;

-- ============================================================
-- 1. CELULAS GEOGRAFICAS
-- Cada celula representa uma unidade da grelha territorial.
-- ============================================================

CREATE TABLE IF NOT EXISTS celulas (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    codigo VARCHAR(80) NOT NULL UNIQUE,

    latitude DECIMAL(10, 7) NOT NULL,
    longitude DECIMAL(10, 7) NOT NULL,

    altitude_m DECIMAL(10, 3) NULL,
    declive_graus DECIMAL(10, 4) NULL,
    elevacao_relativa_m DECIMAL(10, 3) NULL,

    acumulacao_fluxo DECIMAL(16, 4) NULL,
    twi DECIMAL(12, 6) NULL,
    profundidade_depressao_m DECIMAL(10, 3) NULL,

    distancia_drenagem_m DECIMAL(12, 3) NULL,
    densidade_drenagem DECIMAL(12, 6) NULL,

    ocupacao_urbana_pct DECIMAL(7, 4) NULL,
    distancia_costa_m DECIMAL(12, 3) NULL,

    susceptibilidade DECIMAL(8, 6) NULL,

    geometria POLYGON NOT NULL,

    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_celulas_coordenadas (latitude, longitude),
    INDEX idx_celulas_susceptibilidade (susceptibilidade),
    SPATIAL INDEX idx_celulas_geometria (geometria)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 2. REDE DE DRENAGEM
-- Elementos hidrograficos obtidos do OpenStreetMap.
-- ============================================================

CREATE TABLE IF NOT EXISTS rede_drenagem (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    osm_id VARCHAR(80) NOT NULL UNIQUE,

    tipo VARCHAR(50) NOT NULL,
    nome VARCHAR(255) NULL,

    geometria GEOMETRY NOT NULL,

    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_drenagem_tipo (tipo),
    SPATIAL INDEX idx_drenagem_geometria (geometria)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 3. LIMIARES HISTORICOS DE CHUVA
-- Percentis calculados a partir de dados historicos.
-- ============================================================

CREATE TABLE IF NOT EXISTS limiares_chuva (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    periodo_horas SMALLINT UNSIGNED NOT NULL,

    percentil_90 DECIMAL(10, 3) NOT NULL,
    percentil_95 DECIMAL(10, 3) NOT NULL,
    percentil_99 DECIMAL(10, 3) NOT NULL,

    dias_amostrados INT UNSIGNED NOT NULL,
    data_inicio DATE NOT NULL,
    data_fim DATE NOT NULL,

    calculado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_limiar_periodo_data (
        periodo_horas,
        data_inicio,
        data_fim
    ),

    INDEX idx_limiares_periodo (periodo_horas)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 4. PREVISAO DE CHUVA
-- Previsao diaria associada a cada celula geografica.
-- ============================================================

CREATE TABLE IF NOT EXISTS previsao_chuva (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    celula_id BIGINT UNSIGNED NOT NULL,
    data_previsao DATE NOT NULL,

    precipitacao_mm DECIMAL(10, 3) NOT NULL DEFAULT 0,
    precipitacao_max_horaria_mm DECIMAL(10, 3) NULL,

    chuva_antecedente_3d_mm DECIMAL(10, 3) NULL,
    chuva_antecedente_7d_mm DECIMAL(10, 3) NULL,
    chuva_antecedente_14d_mm DECIMAL(10, 3) NULL,

    latitude_modelo DECIMAL(10, 7) NULL,
    longitude_modelo DECIMAL(10, 7) NULL,

    recolhido_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_previsao_celula
        FOREIGN KEY (celula_id)
        REFERENCES celulas(id)
        ON DELETE CASCADE,

    UNIQUE KEY uk_previsao_celula_data (
        celula_id,
        data_previsao
    ),

    INDEX idx_previsao_data (data_previsao)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 5. RISCO DIARIO DE INUNDACAO
-- Resultado da combinacao perigo x susceptibilidade.
-- ============================================================

CREATE TABLE IF NOT EXISTS risco_diario (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    celula_id BIGINT UNSIGNED NOT NULL,
    data_risco DATE NOT NULL,

    perigo DECIMAL(8, 6) NOT NULL,
    susceptibilidade DECIMAL(8, 6) NOT NULL,
    risco DECIMAL(8, 6) NOT NULL,

    nivel_risco TINYINT UNSIGNED NOT NULL,

    precipitacao_prevista_mm DECIMAL(10, 3) NULL,

    calculado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_risco_celula
        FOREIGN KEY (celula_id)
        REFERENCES celulas(id)
        ON DELETE CASCADE,

    UNIQUE KEY uk_risco_celula_data (
        celula_id,
        data_risco
    ),

    INDEX idx_risco_data (data_risco),
    INDEX idx_risco_nivel (nivel_risco),
    INDEX idx_risco_data_nivel (data_risco, nivel_risco),

    CONSTRAINT chk_risco_nivel
        CHECK (nivel_risco BETWEEN 0 AND 3),

    CONSTRAINT chk_risco_valores
        CHECK (
            perigo BETWEEN 0 AND 1
            AND susceptibilidade BETWEEN 0 AND 1
            AND risco BETWEEN 0 AND 1
        )
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

