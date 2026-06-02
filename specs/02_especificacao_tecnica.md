# Especificacao tecnica: manchas urbanas e localidades com populacao

## Escopo

Esta especificacao descreve a geracao de dois GeoPackages independentes:

| Arquivo | Camada interna | Geometria |
| --- | --- | --- |
| `pol_soc_ufp_20260602.gpkg` | `pol_soc_ufp_20260602` | `MULTIPOLYGON` |
| `pnt_soc_upl_20260602.gpkg` | `pnt_soc_upl_20260602` | `POINT` |

Sistema de referencia espacial: `EPSG:4326`.

O nome interno de cada camada corresponde ao nome do respectivo arquivo sem a extensao `.gpkg`.

## Organizacao do repositorio

```text
output/
  pnt_soc_upl_20260602.gpkg
  pol_soc_ufp_20260602.gpkg
scripts/
  gerar_manchas_localidades.py
  validar_saidas.py
specs/
  01_guia_processamento.md
  02_especificacao_tecnica.md
```

Por padrao, os scripts gravam e validam os resultados em `output/`.

## Entradas

### Setores

Arquivo padrao:

`L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data\restricted\soc\censo_setor_basico\IBGE\20260520\00\pol_soc_ctbp_20260520.gpkg`

Camada: `pol_soc_ctbp_20260520`.

Campos obrigatorios:

| Campo | Uso |
| --- | --- |
| `geom` | Geometria do setor censitario |
| `sdb_cd_setor` | Chave para deduplicacao dos setores |
| `sdb_situacao` | Selecao dos setores urbanos |
| `sdb_cd_mun` | Chave de agregacao e relacionamento |
| `sdb_nm_mun` | Nome do municipio |
| `sdb_nm_dist` | Nome do distrito |
| `sdb_v0001` | Total de pessoas residentes no setor |

### Localidades

Arquivo padrao:

`L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data\restricted\loc\localidades\IBGE\20251119\00\pnt_loc_loc_br_20251119.gpkg`

Camada: `pnt_loc_loc_br_20251119`.

Campos obrigatorios:

| Campo | Uso |
| --- | --- |
| `geom` | Coordenada oficial da localidade |
| `sdb_cd_uf` | Codigo da UF |
| `sdb_nm_uf` | Nome da UF |
| `sdb_sigla_uf` | Sigla da UF |
| `sdb_cd_mun` | Chave de relacionamento |
| `sdb_nm_mun` | Nome do municipio |
| `sdb_ct_localidade` | Categoria da localidade |
| `sdb_sct_localidade` | Subcategoria da localidade |
| `sdb_cd_localidade` | Codigo da localidade |
| `sdb_nm_localidade` | Nome da localidade |
| `sdb_lat_localidade` | Latitude informada pela fonte |
| `sdb_long_localidade` | Longitude informada pela fonte |

## Regra de geracao da mancha

### Filtro

```sql
WHERE sdb_situacao = 'Urbana'
  AND sdb_nm_mun = sdb_nm_dist
  AND sdb_cd_mun IS NOT NULL
```

### Deduplicacao dos setores

Os registros sao agrupados por `sdb_cd_setor` e `sdb_cd_mun`.

```sql
SELECT
    sdb_cd_setor,
    sdb_cd_mun,
    MIN(sdb_nm_mun) AS sdb_nm_mun,
    MIN(sdb_nm_dist) AS sdb_nm_dist,
    MAX(COALESCE(sdb_v0001, 0)) AS sdb_v0001,
    ST_Union(geom) AS geom
FROM pol_soc_ctbp_20260520
WHERE sdb_situacao = 'Urbana'
  AND sdb_nm_mun = sdb_nm_dist
  AND sdb_cd_mun IS NOT NULL
GROUP BY sdb_cd_setor, sdb_cd_mun
```

`MAX(sdb_v0001)` evita somar repetidamente a populacao de um mesmo codigo de setor. `ST_Union(geom)` preserva todas as partes geometricas associadas ao codigo.

### Dissolucao municipal

```sql
SELECT
    sdb_cd_mun,
    MIN(sdb_nm_mun) AS sdb_nm_mun,
    MIN(sdb_nm_dist) AS sdb_nm_dist,
    SUM(sdb_v0001) AS sdb_v0001,
    COUNT(*) AS qtd_setores,
    ST_Union(geom) AS geom
FROM setores_unicos
GROUP BY sdb_cd_mun
```

## Regra de selecao das localidades

### Filtro

```sql
WHERE (
        sdb_ct_localidade = 'Cidade'
        AND sdb_sct_localidade IN (
            'Sede Municipal',
            'Capital Estadual',
            'Capital Federal'
        )
      )
   OR sdb_ct_localidade = 'Distrito Estadual de Fernando de Noronha'
```

### Prioridade

Para manter somente um ponto por municipio:

```sql
ROW_NUMBER() OVER (
    PARTITION BY sdb_cd_mun
    ORDER BY CASE sdb_sct_localidade
        WHEN 'Capital Federal' THEN 1
        WHEN 'Capital Estadual' THEN 2
        WHEN 'Sede Municipal' THEN 3
        ELSE 4
    END
)
```

Em seguida, somente registros com `rn = 1` sao mantidos.

### Relacionamento com a mancha

```sql
CAST(localidades.sdb_cd_mun AS INTEGER) = mancha.sdb_cd_mun
```

O `CAST` e necessario porque o codigo municipal esta armazenado como texto na base de localidades e como inteiro na base setorial.

## Campos das saidas

### Mancha urbana

| Campo | Descricao |
| --- | --- |
| `sdb_cd_mun` | Codigo do municipio |
| `sdb_nm_mun` | Nome do municipio |
| `sdb_nm_dist` | Nome do distrito usado como sede |
| `sdb_v0001` | Populacao urbana da sede |
| `qtd_setores` | Quantidade de setores unicos utilizados |
| `geom` | Mancha urbana dissolvida |

### Localidades

| Campo | Descricao |
| --- | --- |
| `sdb_cd_uf` | Codigo da UF |
| `sdb_nm_uf` | Nome da UF |
| `sdb_sigla_uf` | Sigla da UF |
| `sdb_cd_mun` | Codigo do municipio |
| `sdb_nm_mun` | Nome do municipio |
| `sdb_nm_dist` | Nome do distrito usado como sede |
| `sdb_v0001` | Populacao urbana da sede |
| `qtd_setores` | Quantidade de setores unicos utilizados |
| `sdb_ct_localidade` | Categoria oficial da localidade |
| `sdb_sct_localidade` | Subcategoria oficial da localidade |
| `sdb_cd_localidade` | Codigo oficial da localidade |
| `sdb_nm_localidade` | Nome oficial da localidade |
| `sdb_lat_localidade` | Latitude da fonte |
| `sdb_long_localidade` | Longitude da fonte |
| `origem_ponto` | Identificacao da base de origem |
| `geom` | Coordenada oficial |

## Scripts

### Geracao

```powershell
py -3.14 .\scripts\gerar_manchas_localidades.py --overwrite
```

Para informar caminhos diferentes:

```powershell
py -3.14 .\scripts\gerar_manchas_localidades.py `
  --setores "C:\dados\setores.gpkg" `
  --localidades "C:\dados\localidades.gpkg" `
  --output-dir "C:\dados\saida" `
  --overwrite
```

O script utiliza `ogr2ogr.exe`, instalado com o QGIS. Caso necessario:

```powershell
py -3.14 .\scripts\gerar_manchas_localidades.py `
  --ogr2ogr "C:\Program Files\QGIS 3.40.15\bin\ogr2ogr.exe" `
  --overwrite
```

### Validacao

```powershell
py -3.14 .\scripts\validar_saidas.py
```

O validador verifica:

- integridade SQLite;
- nomes das camadas;
- campos obrigatorios;
- total de feicoes;
- total populacional;
- geometrias nulas;
- geometrias invalidas;
- municipios repetidos;
- pontos oficiais dentro e fora da mancha correspondente.

## Resultado verificado em 2 de junho de 2026

| Indicador | Valor |
| --- | ---: |
| Manchas municipais | `5.566` |
| Pontos oficiais associados | `5.566` |
| Setores unicos utilizados | `290.404` |
| Populacao urbana total | `148.874.396` |
| Manchas invalidas | `0` |
| Pontos com geometria nula | `0` |
| Pontos dentro da mancha correspondente | `5.544` |
| Pontos fora da mancha correspondente | `22` |

## Ressalvas

Os `22` pontos fora da mancha nao foram reposicionados. A geometria oficial da base de localidades foi preservada.

O script nao altera os arquivos de entrada. Quando `--overwrite` e utilizado, somente os dois arquivos finais de saida sao substituidos.
