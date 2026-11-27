@'
# HidroLuanda

## Sistema de Monitorização e Previsão do Risco de Inundações

**Âmbito territorial:** Província de Luanda, Angola  
**Versão:** 1.0.0  
**Estado:** Protótipo funcional em desenvolvimento

---

## 1. Apresentação

O **HidroLuanda** é um sistema de informação geográfica destinado
à monitorização e previsão do risco relativo de inundações na
província de Luanda.

A plataforma integra informação geoespacial, características
topográficas, rede de drenagem e dados meteorológicos para
identificar áreas com maior susceptibilidade à acumulação de água
e avaliar a sua exposição à precipitação prevista.

O sistema disponibiliza informação através de uma API e de uma
interface web cartográfica.

## 2. Objectivos

- Representar espacialmente o território de Luanda através de uma
  grelha de células geográficas.
- Caracterizar o relevo e as condições topográficas relevantes
  para a acumulação de água.
- Identificar zonas relativamente susceptíveis a inundações.
- Consultar precipitação histórica e previsão meteorológica.
- Calcular índices relativos de perigo e risco.
- Disponibilizar mapas, indicadores e informação detalhada por célula.
- Apoiar a análise territorial e o planeamento preventivo.

## 3. Arquitectura geral

O projecto está organizado em quatro componentes principais:

### 3.1. Engenharia de dados e geoprocessamento

Responsável pela recolha, preparação, transformação e análise dos
dados geográficos, topográficos e meteorológicos.

### 3.2. Base de dados

MariaDB armazena as células geográficas, a rede de drenagem,
os limiares históricos de precipitação, as previsões meteorológicas
e os resultados diários de risco.

### 3.3. API

A API é desenvolvida com FastAPI e disponibiliza endpoints para
consulta da saúde do sistema, indicadores gerais, mapas de risco
e detalhes das células.

### 3.4. Interface web

A interface utiliza HTML, CSS, JavaScript, Leaflet e ECharts para
apresentar a informação geoespacial e os indicadores analíticos.

---

## 4. Fontes de dados

| Fonte | Utilização |
|---|---|
| OpenStreetMap / Overpass | Limites, rede de drenagem e elementos geográficos |
| Copernicus DEM GLO-30 | Modelo digital de superfície e derivados topográficos |
| Open-Meteo Elevation API | Informação de altitude |
| Open-Meteo Archive API | Histórico de precipitação |
| Open-Meteo Forecast API | Previsão de precipitação |

A cobertura e a qualidade das fontes condicionam os resultados.
Os dados provenientes de OpenStreetMap podem estar incompletos,
e a resolução espacial dos modelos de elevação limita a representação
de determinadas características urbanas.

---

## 5. Processamento geoespacial

O processamento inclui:

1. Preparação dos limites territoriais e da grelha geográfica.
2. Recolha da rede de drenagem.
3. Preparação e reprojecção do modelo digital de elevação.
4. Construção preliminar da máscara terrestre.
5. Condicionamento hidrológico do modelo de elevação.
6. Derivação da direcção e acumulação de fluxo.
7. Cálculo do declive, elevação relativa e índice topográfico de
   humidade.
8. Cálculo do índice de susceptibilidade.
9. Estimação de limiares estatísticos de precipitação.
10. Recolha da previsão meteorológica.
11. Cálculo e armazenamento do risco diário.

### Ferramentas geoespaciais

- Python
- Rasterio
- NumPy
- SciPy
- Shapely
- PyProj
- WhiteboxTools
- SQLAlchemy

---

## 6. Metodologia de susceptibilidade

O índice de susceptibilidade combina quatro componentes:

| Componente | Peso |
|---|---:|
| Índice Topográfico de Humidade (TWI) | 45% |
| Elevação relativa invertida | 30% |
| Declive invertido | 15% |
| Acumulação de fluxo | 10% |

Os componentes são normalizados utilizando os percentis 2 e 98,
com resultado contínuo entre 0 e 1.

A classificação adoptada é:

| Classe | Intervalo |
|---|---|
| Baixa | Inferior a 0,25 |
| Moderada | 0,25 a inferior a 0,50 |
| Alta | 0,50 a inferior a 0,75 |
| Muito alta | Igual ou superior a 0,75 |

Os valores sem suporte de dados suficiente são mantidos como
ausentes (NULL ou NoData). Não são convertidos artificialmente
em susceptibilidade zero.

---

## 7. Metodologia de perigo e risco

O perigo meteorológico é calculado a partir de dois componentes:

`Perigo = 0,60 × Perigo_24h + 0,40 × Perigo_1h`

A normalização utiliza os limiares históricos de precipitação
calculados para os percentis P90, P95 e P99.

O índice final é:

`Risco = Susceptibilidade × Perigo`

A classificação do risco utiliza quatro níveis:

| Classe | Intervalo |
|---|---|
| Baixo | Inferior a 0,25 |
| Moderado | 0,25 a inferior a 0,50 |
| Alto | 0,50 a inferior a 0,75 |
| Muito alto | Igual ou superior a 0,75 |

Os acumulados antecedentes de precipitação são armazenados para
análise, mas não integram a primeira versão do cálculo de risco,
por não existirem limiares históricos equivalentes calibrados
para essas janelas.

---

## 8. Limitações científicas e operacionais

O HidroLuanda é uma ferramenta de triagem e avaliação espacial
relativa. Os resultados não representam probabilidades calibradas
de inundação.

Entre as limitações actuais encontram-se:

- O Copernicus DEM GLO-30 é um modelo digital de superfície,
  não um modelo digital de terreno livre de edifícios e vegetação.
- A cobertura do modelo de elevação não abrange integralmente
  a área provincial.
- A máscara terrestre é preliminar e depende da classificação
  de elementos geográficos costeiros.
- A rede de drenagem OpenStreetMap não representa necessariamente
  todos os canais, colectores ou estruturas hidráulicas.
- Não estão disponíveis dados completos sobre capacidade,
  obstrução e estado de conservação da drenagem.
- Não existe calibração hidráulica com níveis de água, caudais
  ou ocorrências históricas georreferenciadas.
- A resolução espacial e temporal das fontes limita a precisão
  das análises urbanas.
- As previsões meteorológicas podem sofrer actualizações e desvios.

O sistema não substitui levantamentos de campo, medições
hidrológicas, modelação hidráulica ou avaliação técnica especializada.

---

## 9. API

Com a aplicação em execução, a documentação interactiva está
disponível em:

- `/docs` — documentação Swagger.
- `/api/v1/health` — estado da API e da ligação à base de dados.
- `/api/v1/system` — identidade e metadados institucionais.
- `/api/v1/dashboard/overview` — indicadores gerais.
- `/api/v1/risk/map` — dados geográficos de risco.
- `/api/v1/risk/cells/{cell_id}` — detalhe de uma célula.
- `/api/v1/analysis/summary` — séries reais de previsão e risco,
  estatísticas de susceptibilidade e limiares históricos.
- `/api/v1/analysis/map?date=AAAA-MM-DD` — GeoJSON das células,
  incluindo os valores em falta sem os converter em zero.
- `/api/v1/administrative/regions` — limites administrativos GeoJSON
  com atribuição OSM, área geodésica e geometrias originais.
- `/api/v1/administrative/regions/{region_id}/statistics?date=AAAA-MM-DD`
  — contagens e indicadores reais das células dentro da região.
- `/api/v1/administrative/drainage` — rede de drenagem armazenada na
  base de dados.

### Cartografia e limites administrativos

O mapa principal oferece ruas OpenStreetMap, topografia Esri e imagens
de satélite Esri. A atribuição é apresentada no próprio mapa. As
condições de utilização dos mosaicos OSM e Esri aplicam-se, incluindo
os limites dos servidores públicos de mosaicos; instalações com maior
tráfego devem utilizar um serviço contratado ou alojamento próprio.

Os polígonos administrativos vêm de relações `boundary=administrative`
do OpenStreetMap, obtidas em 18-11-2026. A camada disponível contém a
província, seis municípios, quatro distritos urbanos e três relações de
nível administrativo 7 cujo tipo não está confirmado na fonte. Não são
incluídos polígonos de comunas ou bairros porque não foram encontrados
dados verificáveis para esses níveis. A relação da Quiçama está fora
do limite provincial usado pelo próprio OSM e foi excluída. Geometrias
originais não são simplificadas; as coordenadas GeoJSON são longitude,
latitude (OGC:CRS84/EPSG:4326).

Dados OSM são disponibilizados sob ODbL 1.0 e requerem atribuição a
“© OpenStreetMap contributors” e indicação da licença. Fontes,
identificadores das relações e limitações estão em
`data/raw/geografia/fontes_limites_administrativos.json`.
Os indicadores territoriais são calculados no backend a partir das
células e dos registos reais da base de dados; a pertença espacial usa
o ponto central armazenado de cada célula e as coordenadas WGS84. Sem
registos de risco, médias e coberturas são `null`, não zero.

O frontend apresenta seis áreas navegáveis: visão geral, mapa de
risco, precipitação, susceptibilidade, análise de risco e dados e
metodologia. As páginas de análise usam os dados disponibilizados
pelos endpoints, sem séries simuladas.

---

## 10. Ambiente de desenvolvimento

### Requisitos

- Python 3.12
- Node.js e npm
- MariaDB
- PowerShell ou terminal compatível

### Configuração Python

Activar o ambiente virtual:

```powershell
.\env\Scripts\Activate.ps1
```

Iniciar a API (com o MariaDB configurado no ficheiro `.env`):

```powershell
uvicorn api_app.main:app --app-dir src --reload
```

O frontend pode ser aberto em `http://127.0.0.1:8000/` ou num servidor
estático local, como o Live Server do VS Code. Neste último caso, a
interface liga-se automaticamente à API na porta `8000`.