Usuarios distintos por grupos de repositorios de GitHub
Tópicos en Grandes Volúmenes de Datos, Universidad de Concepción
Martín Fuentealba Bizama y Tomás Gutiérrez Bizama

ENTREGA FINAL

¿Cuántas cuentas distintas participan en repositorios de cada período de creación?
¿Cuántas aparecen en dos períodos? Se usa actividad pública de GH Archive del 1
al 31 de marzo de 2024 (744 horas UTC). Un evento aporta actor.id al grupo de
repo.id. Una cuenta cuenta una vez en el grupo aunque visite varios repositorios
o participe en distintos días. El filtro de cuentas automáticas usa el sufijo
literal [bot] en actor.login. Otros tipos de automatización pueden permanecer.

Cómo ejecutar

Linux, g++ con C++17, cabeceras Boost.JSON (Boost >= 1.75), make, gzip y
Python >= 3.11. El verificador usa NumPy. Los gráficos requieren NumPy y
Matplotlib. En Ubuntu las cabeceras vienen en el paquete de desarrollo
libboost-json de la versión de Boost de la distribución. El extractor compila
la implementación de Boost.JSON desde las cabeceras. No requiere enlazarla.

    make -j2
    make prueba

La muestra datos_prueba/grupos.jsonl contiene eventos de dos días. La prueba crea
sus 48 archivos horarios temporales y ejecuta todas las etapas. Se esperan 3
usuarios en Hasta 2017, 3 en Marzo 2024, 2 compartidos y Jaccard 0,5. También
comprueba grupos vacíos, repositorios distintos del mismo grupo, deduplicación,
un [bot], enriquecimiento obtenido en un evento posterior, una rama, dos IDs
adyacentes al corte de marzo y la unión KMV cuando se supera la capacidad k.

Corrida de marzo desde la raíz del repositorio

    ./reproducir.sh ../datosMESCOMPLETO datos/horas resultados/marzo_2024

Para reproducir solo la semana del avance con la agrupación final

    ./reproducir.sh ../datosMESCOMPLETO datos/horas resultados/semana_01_07 2024-03-01 2024-03-07

Para adquirir el mes por primera vez (Bash)

    wget -c -P ../datosMESCOMPLETO https://data.gharchive.org/2024-03-{01..31}-{0..23}.json.gz

TRABAJADORES controla las extracciones en paralelo (4 por defecto). Si ya hay
binarios horarios del avance, se pueden reutilizar sus bloques de disco tras
compararlos byte por byte con la nueva extracción

    BIN_EXISTENTES=/ruta/a/binarios_del_avance ./reproducir.sh ../datosMESCOMPLETO datos/horas salida/mes_repetido

La caché publica cada hora después de leer el gzip hasta el final y verificar su
CRC. Las horas verificadas se reutilizan en otra corrida. Si cambia el archivo
original (tamaño o fecha de modificación), use otra caché. Se requiere una
carpeta de resultados nueva por corrida. El programa comprueba que estén las 24
horas de cada día pedido y valida que los eventos pertenezcan a esa hora UTC.
Para completar o regenerar solo el resumen y los gráficos de una corrida

    python3 src/analizar.py resultados/marzo_2024

Datos y clasificación

El formato horario original contiene repo_id (uint64), actor_id (uint64) y hora
desde Unix epoch (uint32), little-endian. El experimento agrupa según la creación
del REPOSITORIO. La fecha del EVENTO define el día de observación. Se resuelven
las fuentes de toda la ventana antes de asignar usuarios. Por eso un metadato
encontrado el día 30 también se aplica a un evento anterior del mismo repo.

Los ocho grupos en UTC son Hasta 2017, 2018–2019, 2020, 2021, 2022, 2023,
enero–febrero de 2024 y marzo de 2024. En los dos catálogos semanales de
catalogos/ ya están los cruces externos disponibles para los repos observados
del 1 al 7. Para todo el mes se agregan los campos created_at de base.repo y
head.repo en pull_request y de forkee (usando siempre el ID del objeto), y
CreateEvent con ref_type=repository. Un evento de creación de rama o tag no
aporta fecha de creación del repo. Los eventos de bots también pueden aportar
metadatos, pero sus actores se excluyen del conteo. En caso de conflicto se
priorizan metadatos oficiales, metadatos de GH Archive, evento de creación y
fechas de los catálogos adicionales, en ese orden. Los empates dentro de la
misma prioridad conservan el período más antiguo.

El resto se asigna por ID usando siete umbrales calibrados entre IDs con fechas
conocidas, de ambos lados de las medianoches UTC. Cada umbral inicia el período
siguiente. Los valores están en src/grupos.hpp. Esta interpolación entrega un
período estimado. Los repositorios cercanos a un corte pueden cambiar de grupo.
cobertura.csv separa las fuentes y sensibilidad.csv recalcula el universo
sin las estimaciones por ID. validacion_id.csv compara, en los repos fechados,
el grupo documentado con el que se habría deducido numéricamente.

Para repetir con catálogos propios, preparar las horas con preparar_horas.py y
pasar uno o más --catalogo ARCHIVO a src/final.py. Acepta CSV o CSV.gz con los
encabezados repo_id,periodo_creacion,fuente_periodo o repo_id,fecha_creacion_utc,fuente.
Usar fechas ISO AAAA-MM-DD y las etiquetas de método de adquisición y período
descritas en catalogos/README.md. Los catálogos suministrados por opción
reemplazan los dos predeterminados. Los metadatos horarios siempre se incorporan.

Experimentos

E1. HLL, SetSketch y KMV reciben todos los eventos con la semilla 20240304.
Para 3 y 12 KiB de registros por grupo, HLL tiene p=12/14 y 6 bits por registro,
SetSketch tiene 1536/6144 registros de 16 bits (a=20, b=1,001), y KMV conserva
384/1536 hashes de 64 bits. La referencia exacta usa un diccionario por actor
con una máscara de ocho bits de pertenencia. Los errores se calculan contra el
mismo conjunto de eventos. Se informa la media del error absoluto relativo,
mediana, p95, p99 y sesgo para los ocho totales y para las observaciones diarias.
Las cardinalidades exactas nulas se excluyen de los cocientes.

E2. Por cada método y presupuesto se crea un sketch por grupo y día. Se une al
acumulado y se compara el estado completo resultante con la inserción directa de
todos los eventos. HLL y SetSketch unen por máximos. KMV conserva los k menores
hashes distintos de la unión. La agregación mantiene un día activo en memoria.
Cada archivo de estados diarios contiene ocho sketches, el método, el presupuesto,
la versión, la semilla y la huella SHA-256 del catálogo que se usó para clasificar.
Para consultar del 10 al 20 de marzo usando solo estos estados (Bash)

    ./build/evaluar_grupos --unir SetSketch 12288 resultados/marzo_2024/estados/SetSketch-12288/2024-03-{10..20}.sketch

La salida CSV da ambas cardinalidades, la intersección y Jaccard para los 28 pares.
Se pueden elegir HLL, SetSketch o KMV y 3072 o 12288 bytes. En una misma consulta
los estados deben compartir configuración y catálogo. Una consulta sobre la
primera semana extraída del catálogo mensual puede diferir de la corrida semanal
autónoma cuando un metadato posterior mejora la asignación del repositorio.

E3. Se miden los 28 pares entre ocho grupos, incluyendo solapamientos nulos si
los hay. HLL usa inclusión–exclusión acotada, SetSketch usa su estimador conjunto,
y KMV mide qué fracción de los k menores de la unión pertenece a ambos conjuntos.
Si KMV ha visto a lo sumo k valores distintos mantiene el conteo exacto. Se miden
intersección, Jaccard y las dos diferencias. Para dos conjuntos vacíos se usa
J=1. Un error vacío en un rango indica que no había observaciones elegibles.

Cada configuración se ejecuta en un proceso de un hilo sobre el flujo clasificado.
El tiempo directo mide la lectura del bloque en memoria y la actualización de ocho
estados. La columna segundos_total incluye E/S del flujo, dos recorridos de cada
bloque (directo y día), consultas, y uniones. Los tiempos son mediciones de una
corrida en esta máquina con la caché del sistema activa. El RSS incluye memoria
auxiliar y estados de verificación. El presupuesto en KiB corresponde únicamente
al arreglo de un sketch. ventana.json mide por separado la clasificación de repos.
La comparación exacta frente a los sketches es condicional a la clasificación.

Resultados generados en la carpeta de salida. Los comandos de arriba generan
las rutas siguientes sin que sea necesario versionar los archivos de salida.

    resultados/marzo_2024/     31 días, entrega final
    resultados/semana_01_07/    7 días, verificación frente a los totales del avance

Cada carpeta generada contiene RESULTADOS.md, tres figuras PNG y los siguientes datos

    verificacion.json       Control independiente con NumPy desde los binarios horarios
    ventana.json            Ventana UTC, volumen, descartes, plataforma y clasificación
    catalogo.csv.gz         ID, grupo y fuente de cada repo observado
    cobertura.csv           Repositorios y eventos por grupo y fuente
    validacion_id.csv       Matriz de grupos documentados frente a predichos por ID
    cardinalidad.csv        Conteos exactos y estimados por día y ventana completa
    intersecciones.csv      28 pares con J, intersección y ambas diferencias
    estados/                Estados diarios reutilizables por método y presupuesto
    union.csv               Estimación directa, unida y comparación de registros
    recursos.csv            Actualización, merge, consultas, tiempo y pico RSS
    sensibilidad.csv        Usuarios de todos los repos y solo repos documentados
    pares_documentados.csv  Intersecciones y J restringidos a repos documentados
    resumen_cardinalidad.csv  Percentiles, media y sesgo
    resumen_pares.csv       MAE por banda de Jaccard y cantidad de pares

Fuentes

Material del curso, StreamingAleatorizados_Parte2 (HyperLogLog).

Ertl, O. (2021). SetSketch: Filling the Gap between MinHash and HyperLogLog.
PVLDB, 14(11), 2244-2257.
https://doi.org/10.14778/3476249.3476276

Implementación de referencia del paper de SetSketch.
https://github.com/dynatrace-research/set-sketch-paper

Steele, G. L., Lea, D. y Flood, C. H. (2014). Fast splittable pseudorandom
number generators. OOPSLA, 453-472.
https://doi.org/10.1145/2660193.2660195

GH Archive, archivos horarios de eventos públicos de GitHub.
https://www.gharchive.org/
