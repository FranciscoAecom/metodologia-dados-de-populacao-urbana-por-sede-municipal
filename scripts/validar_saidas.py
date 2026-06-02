"""Valida os GeoPackages finais de mancha urbana e localidades."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


ROOT = Path(__file__).absolute().parents[1]
DEFAULT_OUTPUT_DIR = ROOT / "output"
LAYER_MANCHA = "pol_soc_ufp_20260602"
LAYER_PONTOS = "pnt_soc_upl_20260602"
FILE_MANCHA = "pol_soc_ufp_20260602.gpkg"
FILE_PONTOS = "pnt_soc_upl_20260602.gpkg"

EXPECTED_MANCHA_FIELDS = {
    "geom",
    "sdb_cd_mun",
    "sdb_nm_mun",
    "sdb_nm_dist",
    "sdb_v0001",
    "qtd_setores",
}
EXPECTED_PONTOS_FIELDS = {
    "geom",
    "sdb_cd_uf",
    "sdb_nm_uf",
    "sdb_sigla_uf",
    "sdb_cd_mun",
    "sdb_nm_mun",
    "sdb_nm_dist",
    "sdb_v0001",
    "qtd_setores",
    "sdb_ct_localidade",
    "sdb_sct_localidade",
    "sdb_cd_localidade",
    "sdb_nm_localidade",
    "sdb_lat_localidade",
    "sdb_long_localidade",
    "origem_ponto",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Valida os dois GeoPackages finais.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def read_sqlite_summary(
    gpkg: Path, layer: str, required_fields: set[str]
) -> dict[str, int | str]:
    if not gpkg.is_file():
        raise FileNotFoundError(f"Arquivo nao encontrado: {gpkg}")
    with closing(sqlite3.connect(f"file:{gpkg}?mode=ro", uri=True)) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        contents = connection.execute(
            "SELECT table_name FROM gpkg_contents ORDER BY table_name"
        ).fetchall()
        if contents != [(layer,)]:
            raise ValueError(f"Camadas inesperadas em {gpkg}: {contents}")
        fields = {
            row[1] for row in connection.execute(f'PRAGMA table_info("{layer}")')
        }
        missing = required_fields - fields
        if missing:
            raise ValueError(f"Campos ausentes em {layer}: {sorted(missing)}")
        count, population, null_geometry, duplicate_municipality = connection.execute(
            f"""
            SELECT COUNT(*),
                   SUM(sdb_v0001),
                   SUM(CASE WHEN geom IS NULL THEN 1 ELSE 0 END),
                   COUNT(*) - COUNT(DISTINCT sdb_cd_mun)
            FROM "{layer}"
            """
        ).fetchone()
        return {
            "integrity": integrity,
            "count": count,
            "population": population,
            "null_geometry": null_geometry,
            "duplicate_municipality": duplicate_municipality,
        }


def require_geopandas():
    try:
        import geopandas as gpd
    except ImportError as error:
        raise RuntimeError(
            "geopandas nao encontrado. Instale geopandas, shapely e pyogrio "
            "para executar a validacao espacial."
        ) from error
    return gpd


def validate_spatial(mancha_path: Path, pontos_path: Path) -> dict[str, object]:
    gpd = require_geopandas()
    manchas = gpd.read_file(mancha_path, layer=LAYER_MANCHA, engine="pyogrio")
    pontos = gpd.read_file(pontos_path, layer=LAYER_PONTOS, engine="pyogrio")

    invalid_mancha = int((~manchas.geometry.is_valid).sum())
    null_points = int(pontos.geometry.isna().sum())

    polygons = manchas.set_index("sdb_cd_mun").geometry
    points = pontos.set_index("sdb_cd_mun").geometry
    common = polygons.index.intersection(points.index)
    inside = points.loc[common].within(polygons.loc[common], align=True)
    outside_codes = sorted(int(code) for code in inside.index[~inside])

    return {
        "invalid_mancha": invalid_mancha,
        "null_points": null_points,
        "inside_points": int(inside.sum()),
        "outside_points": int((~inside).sum()),
        "outside_codes": outside_codes,
    }


def require_zero(summary: dict[str, int | str], key: str, label: str) -> None:
    if summary[key] != 0:
        raise ValueError(f"{label}: {summary[key]}")


def main() -> int:
    try:
        # Preserve mapped drive letters for consistency with the generator.
        output_dir = parse_args().output_dir.absolute()
        mancha_path = output_dir / FILE_MANCHA
        pontos_path = output_dir / FILE_PONTOS

        mancha = read_sqlite_summary(mancha_path, LAYER_MANCHA, EXPECTED_MANCHA_FIELDS)
        pontos = read_sqlite_summary(pontos_path, LAYER_PONTOS, EXPECTED_PONTOS_FIELDS)
        spatial = validate_spatial(mancha_path, pontos_path)

        if mancha["integrity"] != "ok" or pontos["integrity"] != "ok":
            raise ValueError("Falha no PRAGMA integrity_check.")
        if mancha["count"] != pontos["count"]:
            raise ValueError("Quantidade de manchas e pontos divergente.")
        if mancha["population"] != pontos["population"]:
            raise ValueError("Populacao total de manchas e pontos divergente.")
        require_zero(mancha, "null_geometry", "Manchas com geometria nula")
        require_zero(pontos, "null_geometry", "Pontos com geometria nula")
        require_zero(mancha, "duplicate_municipality", "Municipios duplicados nas manchas")
        require_zero(pontos, "duplicate_municipality", "Municipios duplicados nos pontos")
        if spatial["invalid_mancha"] != 0:
            raise ValueError(f"Manchas invalidas: {spatial['invalid_mancha']}")

        print("VALIDACAO CONCLUIDA")
        print(f"Manchas municipais: {mancha['count']}")
        print(f"Pontos oficiais associados: {pontos['count']}")
        print(f"Populacao urbana total: {mancha['population']}")
        print(f"Manchas invalidas: {spatial['invalid_mancha']}")
        print(f"Pontos com geometria nula: {spatial['null_points']}")
        print(f"Pontos dentro da mancha correspondente: {spatial['inside_points']}")
        print(f"Pontos fora da mancha correspondente: {spatial['outside_points']}")
        if spatial["outside_codes"]:
            print("Codigos municipais dos pontos fora da mancha:")
            print(", ".join(str(code) for code in spatial["outside_codes"]))
        return 0
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"ERRO: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
