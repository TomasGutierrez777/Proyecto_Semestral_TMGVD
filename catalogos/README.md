# Período de creación de los repositorios

Los dos CSV comprimidos son las entradas del cruce del 1 al 7 de marzo de 2024. El catálogo base contiene 3.441.660 repositorios. El suplemento aporta una fecha para 332.595 repositorios cuyo período se había inferido por ID. En conjunto respaldan el período de 2.349.257 repositorios de esa semana. Al ejecutar el mes, el clasificador vuelve a buscar evidencia en los 744 archivos horarios y publica la cobertura efectiva.

| Fuente aceptada | Evidencia |
|---|---|
| `github_metadatos` | GitHub Multilingual Repositories, cruce entre repository_id y created_at. [Catálogo oficial](https://github.com/github/multilingual-repositories/tree/3d63dbdb61f69663486309a1f8805a1c8eb4a353/data/repository_metadata) |
| `gh_archive_metadatos` | ID y created_at del mismo objeto de repositorio en un pull request o fork. [GH Archive](https://www.gharchive.org/) |
| `gh_archive_evento_creacion` | Fecha de un CreateEvent de tipo repository para el repo observado. [GH Archive](https://www.gharchive.org/) |
| `powerset_por_id` | Catálogo Powerset, cruce por ID. [Research Data](https://github.com/powerset-co/research-data) |
| `huggingface_40m_por_nombre` | Coincidencia de nombre completo. [GitHub Repos Metadata 40M](https://huggingface.co/datasets/ibragim-bad/github-repos-metadata-40M) |
| `huggingface_3_estrellas_por_nombre` | Coincidencia de nombre completo. [GitHub Repos Metadata ≥3 estrellas](https://huggingface.co/datasets/Mieaz/github-repos-metadata-ge3) |
| `clickhouse_por_nombre` | Coincidencia de nombre completo en el catálogo público de ClickHouse. [Playground](https://play.clickhouse.com/) |
| `estimado_por_id` | Período asignado por umbrales numéricos del ID, con límites en src/grupos.hpp. |

Los cruces semanales por nombre descartaron nombres ambiguos, fechas posteriores a la observación y fechas incompatibles con el rango de IDs conocido alrededor de esa fecha. Una transferencia o un cambio de nombre puede reducir la cobertura. En el catálogo mensual cada repositorio observado conserva una fuente para que el cruce sea auditable.

Las etiquetas de período son `hasta_2017`, `2018_2019`, `2020`, `2021`, `2022`, `2023`, `2024_enero_febrero` y `2024_marzo`.

| Archivo | SHA-256 |
|---|---|
| catalogo_repos_periodo_creacion_2024-03-01_a_07.csv.gz | `0af7845ab1ce6055d8cd2a7a40b9a6144f3c840a36014c99655fd5697e69e286` |
| fechas_creacion_adicionales_2024-03-01_a_07.csv.gz | `1459997e9f56fb021d612f5c73b95e54bd6da2b080bb641430150838f0b75146` |
