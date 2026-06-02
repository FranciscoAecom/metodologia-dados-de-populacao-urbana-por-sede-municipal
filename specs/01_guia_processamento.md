# Guia: populacao urbana das sedes municipais

## Objetivo

Este processamento cria dois arquivos geograficos simples de usar:

1. `mancha_urbana_populacao.gpkg`: mostra a area urbana da sede de cada municipio como poligono.
2. `localidades_populacao_urbana.gpkg`: mostra a sede de cada municipio como ponto oficial do IBGE.

Os dois arquivos carregam a populacao urbana residente calculada a partir dos setores censitarios.

## Organizacao do repositorio

```text
output/
  localidades_populacao_urbana.gpkg
  mancha_urbana_populacao.gpkg
scripts/
  gerar_manchas_localidades.py
  validar_saidas.py
specs/
  01_guia_processamento.md
  02_especificacao_tecnica.md
```

Os arquivos finais ficam na pasta `output/`. Os scripts podem ser executados a partir da raiz deste repositorio.

## Fontes utilizadas

### Setores censitarios com populacao

Arquivo:

`L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data\restricted\soc\censo_setor_basico\IBGE\20260520\00\pol_soc_ctbp_20260520.gpkg`

Camada:

`pol_soc_ctbp_20260520`

Cada registro representa um setor censitario. O arquivo ja possui o campo `sdb_v0001`, que informa a quantidade total de pessoas residentes no setor. Portanto, nao foi necessario buscar uma tabela externa de populacao.

### Localidades oficiais do IBGE

Arquivo:

`L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data\restricted\loc\localidades\IBGE\20251119\00\pnt_loc_loc_br_20251119.gpkg`

Camada:

`pnt_loc_loc_br_20251119`

Essa base fornece as coordenadas oficiais das sedes municipais, capitais estaduais, capital federal e de Fernando de Noronha.

## Passo a passo

### Passo 1: selecionar apenas a area urbana da sede

O arquivo original possui setores urbanos e rurais, inclusive setores de distritos que nao correspondem a sede administrativa do municipio.

Foram mantidos apenas os registros que atendem simultaneamente aos dois filtros:

```text
sdb_situacao = 'Urbana'
sdb_nm_mun = sdb_nm_dist
```

Em termos simples:

- o primeiro filtro remove os setores rurais;
- o segundo mantem o distrito que possui o mesmo nome do municipio, usado como representacao da sede municipal.

### Passo 2: evitar contagem duplicada

Foi identificado que alguns codigos de setor aparecem mais de uma vez na fonte.

Para evitar somar os mesmos moradores repetidamente, os registros foram agrupados pelo campo:

```text
sdb_cd_setor
```

Dentro da area filtrada existiam `421` registros excedentes decorrentes dessas repeticoes. Sem essa correcao, a populacao seria superestimada em `98.859` pessoas.

### Passo 3: formar a mancha urbana

Os setores unicos foram unidos geometricamente por municipio:

```text
sdb_cd_mun
```

Ao mesmo tempo, a populacao de cada setor foi somada. O resultado foi gravado em:

`mancha_urbana_populacao.gpkg`

Cada registro desse arquivo corresponde a um municipio e possui:

- o codigo do municipio;
- o nome do municipio;
- o nome do distrito da sede;
- a populacao urbana da sede;
- a quantidade de setores censitarios considerados;
- a geometria da mancha urbana.

### Passo 4: selecionar os pontos oficiais

A base de localidades possui diferentes tipos de pontos. Foram selecionadas as localidades classificadas como:

```text
sdb_ct_localidade = 'Cidade'
```

com uma destas subclasses:

```text
Capital Federal
Capital Estadual
Sede Municipal
```

Fernando de Noronha foi incluido pela classificacao especifica:

```text
sdb_ct_localidade = 'Distrito Estadual de Fernando de Noronha'
```

Quando uma capital aparece duas vezes, uma vez como capital e outra como sede municipal, somente um ponto e mantido. A prioridade adotada e:

1. `Capital Federal`
2. `Capital Estadual`
3. `Sede Municipal`
4. `Distrito Estadual de Fernando de Noronha`

### Passo 5: associar a populacao aos pontos

Os pontos oficiais foram ligados as manchas urbanas pelo codigo do municipio:

```text
sdb_cd_mun
```

O resultado foi gravado em:

`localidades_populacao_urbana.gpkg`

Cada ponto possui a populacao urbana calculada para sua respectiva sede.

## Resultados finais

### `mancha_urbana_populacao.gpkg`

- Tipo de geometria: multipoligono.
- Quantidade de municipios: `5.566`.
- Quantidade de setores unicos utilizados: `290.404`.
- Populacao urbana total somada: `148.874.396`.
- Geometrias invalidas: `0`.

### `localidades_populacao_urbana.gpkg`

- Tipo de geometria: ponto.
- Quantidade de municipios: `5.566`.
- Geometrias nulas: `0`.
- Populacao urbana total associada: `148.874.396`.

## Observacoes importantes

O Brasil possui mais codigos municipais na base de localidades do que manchas geradas pelo filtro adotado. Quatro municipios nao possuem uma mancha resultante do criterio `Urbana` e `nome do municipio = nome do distrito`: `Luis Correia`, `Belem do Sao Francisco`, `Una` e `Sao Paulo`. `Boa Esperanca do Norte` aparece na base de localidades, mas nao na fonte setorial utilizada.

Tambem existem `22` pontos oficiais que nao ficam geometricamente dentro da mancha urbana filtrada do proprio municipio. Os pontos foram mantidos porque representam a coordenada oficial da base de localidades do IBGE. Essa diferenca pode ocorrer por causa da posicao cadastral do marcador ou da delimitacao dos setores urbanos.

## Como executar novamente

O script principal esta em:

`scripts/gerar_manchas_localidades.py`

Para validar arquivos ja gerados:

`scripts/validar_saidas.py`

Consulte a especificacao tecnica para os comandos completos.
