"""Gera manchas urbanas de sedes e localidades oficiais com populacao."""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path


ROOT = Path(__file__).absolute().parents[1]
DEFAULT_SETORES = Path(
    r"L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data"
    r"\restricted\soc\censo_setor_basico\IBGE\20260520\00"
    r"\pol_soc_ctbp_20260520.gpkg"
)
DEFAULT_LOCALIDADES = Path(
    r"L:\Secure_DCS\BRBLH1PINFW001\COE_Digital\coe_digital_data\silver_data"
    r"\restricted\loc\localidades\IBGE\20251119\00\pnt_loc_loc_br_20251119.gpkg"
)
DEFAULT_OUTPUT_DIR = ROOT / "output"

LAYER_SETORES = "pol_soc_ctbp_20260520"
LAYER_LOCALIDADES = "pnt_loc_loc_br_20251119"
LAYER_MANCHA = "pol_soc_ufp_20260602"
LAYER_PONTOS = "pnt_soc_upl_20260602"
FILE_MANCHA = "pol_soc_ufp_20260602.gpkg"
FILE_PONTOS = "pnt_soc_upl_20260602.gpkg"

REQUIRED_SETORES = {
    "geom",
    "sdb_cd_setor",
    "sdb_situacao",
    "sdb_cd_mun",
    "sdb_nm_mun",
    "sdb_nm_dist",
    "sdb_v0001",
}
REQUIRED_LOCALIDADES = {
    "geom",
    "sdb_cd_uf",
    "sdb_nm_uf",
    "sdb_sigla_uf",
    "sdb_cd_mun",
    "sdb_nm_mun",
    "sdb_ct_localidade",
    "sdb_sct_localidade",
    "sdb_cd_localidade",
    "sdb_nm_localidade",
    "sdb_lat_localidade",
    "sdb_long_localidade",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gera os GeoPackages de mancha urbana e localidades com populacao."
    )
    parser.add_argument("--setores", type=Path, default=DEFAULT_SETORES)
    parser.add_argument("--localidades", type=Path, default=DEFAULT_LOCALIDADES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--ogr2ogr", type=Path, help="Caminho opcional para ogr2ogr.exe.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Substitui somente os dois GeoPackages finais caso ja existam.",
    )
    return parser.parse_args()


def locate_ogr2ogr(explicit_path: Path | None) -> Path:
    candidates = [
        explicit_path,
        Path(shutil.which("ogr2ogr")) if shutil.which("ogr2ogr") else None,
        Path(r"C:\Program Files\QGIS 3.40.15\bin\ogr2ogr.exe"),
    ]
    candidates.extend(sorted(Path(r"C:\Program Files").glob(r"QGIS *\bin\ogr2ogr.exe")))
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "ogr2ogr.exe nao encontrado. Instale o QGIS ou informe --ogr2ogr."
    )


def command_environment(ogr2ogr: Path) -> dict[str, str]:
    env = os.environ.copy()
    qgis_root = ogr2ogr.parent.parent
    gdal_data = qgis_root / "apps" / "gdal" / "share" / "gdal"
    if gdal_data.is_dir():
        env.setdefault("GDAL_DATA", str(gdal_data))
    return env


def run(command: list[str], env: dict[str, str]) -> None:
    print("+", subprocess.list2cmdline(command))
    subprocess.run(command, check=True, env=env)


def require_file(path: Path, description: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{description} nao encontrado: {path}")


def table_columns(gpkg: Path, layer: str) -> set[str]:
    with closing(sqlite3.connect(f"file:{gpkg}?mode=ro", uri=True)) as connection:
        exists = connection.execute(
            "SELECT 1 FROM gpkg_contents WHERE table_name = ?", (layer,)
        ).fetchone()
        if not exists:
            raise ValueError(f"Camada {layer!r} nao encontrada em {gpkg}")
        return {
            row[1] for row in connection.execute(f'PRAGMA table_info("{layer}")')
        }


def require_columns(gpkg: Path, layer: str, required: set[str]) -> None:
    missing = required - table_columns(gpkg, layer)
    if missing:
        raise ValueError(
            f"Campos ausentes na camada {layer!r} de {gpkg}: {sorted(missing)}"
        )


def ensure_outputs_available(outputs: list[Path], overwrite: bool) -> None:
    existing = [path for path in outputs if path.exists()]
    if existing and not overwrite:
        formatted = "\n".join(f"- {path}" for path in existing)
        raise FileExistsError(
            "Arquivos finais ja existem. Use --overwrite para substitui-los:\n"
            + formatted
        )


def sqlite_summary(gpkg: Path, layer: str) -> tuple[int, int]:
    with closing(sqlite3.connect(f"file:{gpkg}?mode=ro", uri=True)) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"Falha de integridade SQLite em {gpkg}: {integrity}")
        count, population = connection.execute(
            f'SELECT COUNT(*), SUM(sdb_v0001) FROM "{layer}"'
        ).fetchone()
        return count, population


def replace_output(staged: Path, final: Path) -> None:
    final.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(10):
        try:
            os.replace(staged, final)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.5)


def remove_temporary_file(path: Path) -> None:
    for attempt in range(10):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if attempt == 9:
                print(f"AVISO: nao foi possivel remover arquivo temporario: {path}")
                return
            time.sleep(0.5)


def build_outputs(args: argparse.Namespace) -> None:
    # Preserve mapped drive letters. Some GDAL builds cannot create a GPKG
    # when pathlib resolves a mapped drive such as L: to its UNC equivalent.
    setores = args.setores.absolute()
    localidades = args.localidades.absolute()
    output_dir = args.output_dir.absolute()
    mancha_output = output_dir / FILE_MANCHA
    pontos_output = output_dir / FILE_PONTOS

    require_file(setores, "GeoPackage de setores")
    require_file(localidades, "GeoPackage de localidades")
    require_columns(setores, LAYER_SETORES, REQUIRED_SETORES)
    require_columns(localidades, LAYER_LOCALIDADES, REQUIRED_LOCALIDADES)
    ensure_outputs_available([mancha_output, pontos_output], args.overwrite)

    ogr2ogr = locate_ogr2ogr(args.ogr2ogr)
    env = command_environment(ogr2ogr)
    output_dir.mkdir(parents=True, exist_ok=True)

    sql_mancha = f"""
SELECT sdb_cd_mun,
       MIN(sdb_nm_mun) AS sdb_nm_mun,
       MIN(sdb_nm_dist) AS sdb_nm_dist,
       SUM(sdb_v0001) AS sdb_v0001,
       COUNT(*) AS qtd_setores,
       ST_Union(geom) AS geom
FROM (
    SELECT sdb_cd_setor,
           sdb_cd_mun,
           MIN(sdb_nm_mun) AS sdb_nm_mun,
           MIN(sdb_nm_dist) AS sdb_nm_dist,
           MAX(COALESCE(sdb_v0001, 0)) AS sdb_v0001,
           ST_Union(geom) AS geom
    FROM {LAYER_SETORES}
    WHERE sdb_situacao = 'Urbana'
      AND sdb_nm_mun = sdb_nm_dist
      AND sdb_cd_mun IS NOT NULL
    GROUP BY sdb_cd_setor, sdb_cd_mun
) setores_unicos
GROUP BY sdb_cd_mun
"""

    sql_localidades = f"""
SELECT * FROM (
    SELECT geom,
           sdb_cd_uf,
           sdb_nm_uf,
           sdb_sigla_uf,
           sdb_cd_mun,
           sdb_nm_mun,
           sdb_ct_localidade,
           sdb_sct_localidade,
           sdb_cd_localidade,
           sdb_nm_localidade,
           sdb_lat_localidade,
           sdb_long_localidade,
           ROW_NUMBER() OVER (
               PARTITION BY sdb_cd_mun
               ORDER BY CASE sdb_sct_localidade
                   WHEN 'Capital Federal' THEN 1
                   WHEN 'Capital Estadual' THEN 2
                   WHEN 'Sede Municipal' THEN 3
                   ELSE 4
               END
           ) AS rn
    FROM {LAYER_LOCALIDADES}
    WHERE (
            sdb_ct_localidade = 'Cidade'
            AND sdb_sct_localidade IN (
                'Sede Municipal',
                'Capital Estadual',
                'Capital Federal'
            )
          )
       OR sdb_ct_localidade = 'Distrito Estadual de Fernando de Noronha'
) selecionadas
WHERE rn = 1
"""

    sql_join = f"""
SELECT l.sdb_cd_uf,
       l.sdb_nm_uf,
       l.sdb_sigla_uf,
       CAST(l.sdb_cd_mun AS INTEGER) AS sdb_cd_mun,
       l.sdb_nm_mun,
       m.sdb_nm_dist,
       m.sdb_v0001,
       m.qtd_setores,
       l.sdb_ct_localidade,
       l.sdb_sct_localidade,
       l.sdb_cd_localidade,
       l.sdb_nm_localidade,
       l.sdb_lat_localidade,
       l.sdb_long_localidade,
       'IBGE pnt_loc_loc_br_20251119' AS origem_ponto,
       l.geom
FROM localidades_ibge_temp l
JOIN {LAYER_MANCHA} m
  ON CAST(l.sdb_cd_mun AS INTEGER) = m.sdb_cd_mun
"""

    suffix = uuid.uuid4().hex
    combined = output_dir / f".processamento_{suffix}.gpkg"
    staged_mancha = output_dir / f".pol_soc_ufp_20260602_{suffix}.gpkg"
    staged_pontos = output_dir / f".pnt_soc_upl_20260602_{suffix}.gpkg"
    temporary_files = [combined, staged_mancha, staged_pontos]
    try:
        run(
            [
                str(ogr2ogr),
                "-f",
                "GPKG",
                str(combined),
                str(setores),
                "-dialect",
                "sqlite",
                "-sql",
                sql_mancha,
                "-nln",
                LAYER_MANCHA,
                "-nlt",
                "MULTIPOLYGON",
                "-lco",
                "SPATIAL_INDEX=YES",
            ],
            env,
        )
        run(
            [
                str(ogr2ogr),
                "-f",
                "GPKG",
                "-update",
                str(combined),
                str(localidades),
                "-dialect",
                "sqlite",
                "-sql",
                sql_localidades,
                "-nln",
                "localidades_ibge_temp",
                "-nlt",
                "POINT",
                "-lco",
                "SPATIAL_INDEX=YES",
            ],
            env,
        )
        run(
            [
                str(ogr2ogr),
                "-f",
                "GPKG",
                "-update",
                str(combined),
                str(combined),
                "-dialect",
                "sqlite",
                "-sql",
                sql_join,
                "-nln",
                LAYER_PONTOS,
                "-nlt",
                "POINT",
                "-lco",
                "SPATIAL_INDEX=YES",
            ],
            env,
        )
        run(
            [
                str(ogr2ogr),
                "-f",
                "GPKG",
                str(staged_mancha),
                str(combined),
                LAYER_MANCHA,
                "-nln",
                LAYER_MANCHA,
                "-lco",
                "SPATIAL_INDEX=YES",
            ],
            env,
        )
        run(
            [
                str(ogr2ogr),
                "-f",
                "GPKG",
                str(staged_pontos),
                str(combined),
                LAYER_PONTOS,
                "-nln",
                LAYER_PONTOS,
                "-lco",
                "SPATIAL_INDEX=YES",
            ],
            env,
        )

        mancha_count, mancha_population = sqlite_summary(staged_mancha, LAYER_MANCHA)
        pontos_count, pontos_population = sqlite_summary(staged_pontos, LAYER_PONTOS)
        if mancha_count != pontos_count:
            raise ValueError(
                f"Quantidade divergente: {mancha_count} manchas e {pontos_count} pontos."
            )
        if mancha_population != pontos_population:
            raise ValueError(
                "Populacao divergente entre manchas e pontos: "
                f"{mancha_population} != {pontos_population}."
            )

        replace_output(staged_mancha, mancha_output)
        replace_output(staged_pontos, pontos_output)
    finally:
        for temporary_file in temporary_files:
            remove_temporary_file(temporary_file)

    print("\nArquivos gerados com sucesso:")
    print(f"- {mancha_output}")
    print(f"- {pontos_output}")
    print(f"Municipios: {mancha_count}")
    print(f"Populacao urbana total: {mancha_population}")
    print("Execute scripts/validar_saidas.py para a auditoria espacial detalhada.")


def main() -> int:
    try:
        build_outputs(parse_args())
        return 0
    except (FileNotFoundError, FileExistsError, ValueError, subprocess.CalledProcessError) as error:
        print(f"ERRO: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
