#!/usr/bin/env bash
set -euo pipefail

# Run from any working directory; the script lives in the project root.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

usage() {
    cat <<'HELP'
Использование: ./run.sh [--ru|--en] [--map] [--monsters] [--items] [--all]
                      [--layout MODE] [-u|--uniform-size] [-U|--uniform-1500]
                      [--debug|--fragments] [--coords|--no-coords]
                      [--svg-only|--raster]

Язык исходной игры:
  --ru            Русская floppy-версия (RU1.05, по умолчанию)
  --en            Английская floppy-версия (E1.23)

Что экспортировать:
  --map           Карты уровней
  --monsters      Монстры, экипировка, эталонные профили и анимации
  --items         Предметы, оружие, инвентарные, мировые и метательные спрайты
  --all           Все категории (по умолчанию, если категория не выбрана)

Оформление карт:
  --layout MODE   Компоновка карт:
                    cropped  - по содержимому, без внешних пустых полей (по умолчанию)
                    grid     - полная сетка 32x32
                    compact  - отдельные фрагменты с абсолютными координатами
                    auto     - compact при числе фрагментов до 8 включительно, иначе grid
                  Можно указать также --layout=MODE; имеет приоритет над MAP_LAYOUT.
  -u, --uniform-size
                  Единый холст 4:3 (не менее 1680x1260, без масштабирования клеток)
                  Карта по центру слева, выровнена по верху легенды; фон общий.
  -U, --uniform-1500
                  Фиксированный единый холст 1500x1125 (4:3, без масштабирования)
                  Если выбранная карта не помещается, экспорт завершается ошибкой.
  --debug         Полная исходная карта, служебные фрагменты, диагностика,
                  ID, преграды WLL, пунктирные контуры и координатные оси
  --fragments     Синоним --debug
  --coords        Показать координатные оси (по умолчанию скрыты, с --debug видимы)
  --no-coords     Скрыть координатные оси, в том числе с --debug
                  Если заданы обе опции осей, действует последняя.
  --svg-only      Только карты в формате SVG
  --raster        SVG, PNG и WebP без потерь (по умолчанию)

Справка:
  -h, --help      Показать эту справку без запуска экспорта

Переменные окружения:
  MAP_LAYOUT        cropped (по умолчанию), grid, compact, auto
  MAP_RASTER        1 (по умолчанию) - PNG/WebP; 0 - только SVG
  MONSTER_FRAME_MS  Длительность кадра эталонной анимации (по умолчанию 150 мс)
  Опции командной строки имеют приоритет над MAP_LAYOUT и MAP_RASTER.

Примеры (отдельные запуски):
  ./run.sh                          # Все ресурсы
  ./run.sh --en --map               # Карты из английской версии игры
  ./run.sh --map --items            # Карты и предметы
  ./run.sh --map -u                 # Карты с единым холстом (--uniform-size)
  ./run.sh --map -U                 # Карты с фиксированным холстом 1500x1125
  ./run.sh --map --debug --no-coords # Диагностика без координатных осей
  ./run.sh --map --svg-only         # Только SVG

Категории можно сочетать в любом порядке. --all включает все категории.
Результаты сохраняются в output/. Ресурсы в output/extracted/ используются повторно,
если игра и язык не изменились. Существующие результаты не перезаписываются:
перед повторным экспортом переместите только файлы нужной категории.
При смене игры или языка переместите весь каталог output/.
Карты создаются на русском и английском языках независимо от языка исходника.
HELP
}
fail() { printf 'Ошибка: %s\n' "$*" >&2; exit 1; }
lang=ru
lang_seen=
maps=0 monsters=0 items=0
map_layout=${MAP_LAYOUT:-cropped}
map_debug=0
map_uniform_mode=none
map_coords=
map_raster=${MAP_RASTER:-1}
while (( $# )); do
    arg=$1
    shift
    case "$arg" in
        --ru|--en)
            if [[ -n "$lang_seen" && "$lang_seen" != "$arg" ]]; then
                printf 'Выберите только один язык исходной игры: --ru или --en.\n' >&2
                exit 2
            fi
            lang_seen=$arg; lang=${arg#--} ;;
        --map) maps=1 ;;
        --debug|--fragments) map_debug=1 ;;
        -u|--uniform-size) map_uniform_mode=auto ;;
        -U|--uniform-1500) map_uniform_mode=fixed1500 ;;
        --coords|--no-coords) map_coords=$arg ;;
        --svg-only) map_raster=0 ;;
        --raster) map_raster=1 ;;
        --monsters) monsters=1 ;;
        --items) items=1 ;;
        --all) maps=1; monsters=1; items=1 ;;
        --layout)
            if (( ! $# )); then printf 'Не указано значение для --layout.\n' >&2; exit 2; fi
            map_layout=$1; shift ;;
        --layout=*) map_layout=${arg#--layout=} ;;
        -h|--help) usage; exit 0 ;;
        *) printf 'Неизвестная опция: %s\n' "$arg" >&2; usage >&2; exit 2 ;;
    esac
done
if (( !maps && !monsters && !items )); then
    maps=1; monsters=1; items=1
fi
all=0
if (( maps && monsters && items )); then all=1; fi
case "$map_layout" in
    cropped|grid|compact|auto) ;;
    *) printf 'Недопустимая компоновка карт: %s (допустимы cropped, grid, compact или auto).\n' "$map_layout" >&2; exit 2 ;;
esac

case "$map_raster" in
    0|1) ;;
    *) fail "MAP_RASTER должна иметь значение 0 или 1." ;;
esac

src=src
out=output
extracted="$out/extracted"
general="$extracted/GENERAL"
manifest="$out/manifest-local.tsv"
source_stamp="$out/source.sha256"
[[ -d game && -f "$src/Makefile" ]] || fail 'Рядом с run.sh должны находиться каталог game/ и файл src/Makefile.'
[[ ! -L "$out" ]] || fail 'output/ не должен быть символической ссылкой.'

# Refuse collisions before building or changing any results. A map-only run
# never touches the item or monster outputs, and vice versa.
requested=()
if (( maps )); then requested+=("$out/maps"); fi
if (( items )); then
    requested+=("$out/items-local.tsv" "$out/item-frames" "$out/items-all"
                "$out/items-named" "$out/item-world" "$out/item-thrown")
fi
if (( monsters )); then
    requested+=("$out/emc.tsv" "$out/fx.tsv" "$extracted/level-palettes"
                "$out/game-monsters" "$out/reference-monsters"
                "$out/animation-monsters" "$out/equipment" "$out/full-monsters"
                "$out/monster-atlas.png" "$out/monster-atlas.tsv")
fi
if (( all )); then requested+=("$out/shp-audit.tsv"); fi
collisions=()
for path in "${requested[@]}"; do
    if [[ -e "$path" || -L "$path" ]]; then collisions+=("$path"); fi
done
if (( ${#collisions[@]} )); then
    printf 'Результаты выбранных категорий уже существуют. Перед повторным запуском переместите только следующие файлы и каталоги:\n' >&2
    printf '  %s\n' "${collisions[@]}" >&2
    exit 1
fi

# Same file selection as lol-extract (top-level PAK and TLK, case-insensitive).
# The source stamp includes the language because decoded text tables depend on it.
mapfile -d '' archives < <(find -L game -maxdepth 1 -type f \( -iname '*.pak' -o -iname '*.tlk' \) -print0 | LC_ALL=C sort -z)
(( ${#archives[@]} )) || fail 'В каталоге game/ не найдены архивы PAK/TLK.'
source_signature=$(printf 'language=%s\n' "$lang"; sha256sum -- "${archives[@]}")
mode=fresh
if [[ -e "$out" ]]; then
    [[ -d "$out" ]] || fail 'output существует, но не является каталогом.'
    if [[ -d "$extracted" && ! -L "$extracted" && -f "$manifest" && ! -L "$manifest" ]]; then
        if [[ -L "$source_stamp" ]]; then fail 'Недопустимая символическая ссылка: output/source.sha256'; fi
        if [[ -f "$source_stamp" ]]; then
            cmp -s "$source_stamp" <(printf '%s\n' "$source_signature") || \
                fail 'Архивы игры или язык исходника не соответствуют output/source.sha256. Переместите каталог output/.'
            mode=reuse
        elif [[ -e "$source_stamp" ]]; then
            fail 'Некорректный файл output/source.sha256. Переместите каталог output/.'
        else
            # Legacy output (<= 0.7.1): verify the actual extracted bytes and
            # text tables against a new temporary extraction before adopting.
            mode=verify
        fi
    elif [[ -z "$(find "$out" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
        mode=fresh
    else
        fail 'В output/ отсутствуют полные данные extracted/ и/или manifest-local.tsv. Переместите каталог output/.'
    fi
fi

# Build only executables required by the selected categories. Preserve the
# historical full build when every category is requested.
targets=()
if (( all )); then
    targets=(all)
else
    if [[ "$mode" != reuse ]]; then targets+=(lol-extract); fi
    if (( items )); then targets+=(lol-items lol-shapes lol-export); fi
    if (( monsters )); then targets+=(lol-emc lol-level-palettes lol-monsters lol-monster-probe); fi
fi
if (( ${#targets[@]} )); then make -C "$src" -j"$(nproc)" "${targets[@]}"; fi
mkdir -p -- "$out"
trap 'printf "Экспорт прерван (строка %s). Частичные результаты в output/.\n" "$LINENO" >&2' ERR
export PYTHONDONTWRITEBYTECODE=1

extract_args=()
if [[ "$lang" == en ]]; then
    extract_args+=(--en)
    en_table="$general/LANDS.ENG.tsv"
    ru_table="$src/lands-ru.tsv"
else
    en_table="$src/lands-en.tsv"
    ru_table="$general/LANDS.ENG.tsv"
fi
if [[ "$mode" == fresh ]]; then
    "$src/lol-extract" "${extract_args[@]}" extract game "$extracted" > "$manifest"
    printf '%s\n' "$source_signature" > "$source_stamp"
elif [[ "$mode" == verify ]]; then
    printf 'Проверка ранее извлечённых ресурсов extracted/ по архивам из game/ (%s)...\n' "$lang"
    tmp=$(mktemp -d "$out/.verify-source.XXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    "$src/lol-extract" "${extract_args[@]}" extract game "$tmp/extracted" > "$tmp/manifest-local.tsv"
    if ! cmp -s "$manifest" "$tmp/manifest-local.tsv" || \
       ! diff -qr --exclude=level-palettes "$extracted" "$tmp/extracted"; then
        fail 'Извлечённые ресурсы или язык не соответствуют архивам из game/. Переместите каталог output/.'
    fi
    printf '%s\n' "$source_signature" > "$source_stamp"
    rm -rf -- "$tmp"
    trap - EXIT
    printf 'Ранее извлечённые ресурсы проверены; используем их повторно.\n'
else
    printf 'Повторно используем output/extracted/ (контрольные суммы архивов игры и язык исходника совпадают).\n'
fi

if (( maps )); then
    # Maps: original CMZ/WLL geometry and localized XXX legends.
    map_options=(--source-lang "$lang" --layout "$map_layout")
    if (( map_debug )); then map_options+=(--debug); fi
    case "$map_uniform_mode" in
        auto) map_options+=(--uniform-size) ;;
        fixed1500) map_options+=(--uniform-canvas 1500x1125) ;;
    esac
    if [[ -n "$map_coords" ]]; then map_options+=("$map_coords"); fi
    if [[ "$map_raster" == 1 ]]; then map_options+=(--raster); else map_options+=(--svg-only); fi
    python3 "$src/level_maps.py" "$extracted" "$out/maps" "${map_options[@]}"
fi

if (( items )); then
    # Items: named icons, unique icons, world sprites and thrown objects.
    "$src/lol-items" "$general/ONETIME.INF" "$en_table" "$ru_table" > "$out/items-local.tsv"
    "$src/lol-shapes" "$general/ITEMICN.SHP" "$general/PLAYFLD.CPS" "$out/item-frames"
    "$src/lol-export" --all "$out/items-local.tsv" "$out/item-frames" "$out/items-all"
    "$src/lol-export" --unique-generic "$out/items-local.tsv" "$out/item-frames" "$out/items-named"
    "$src/lol-shapes" "$general/ITEMSHP.SHP" "$general/PLAYFLD.CPS" "$out/item-world"
    "$src/lol-shapes" "$general/THROWN.SHP" "$general/PLAYFLD.CPS" "$out/item-thrown"
fi

if (( monsters )); then
    # Monsters: EMC scripts, palettes, transparency, all level-specific sets.
    "$src/lol-emc" "$extracted" > "$out/emc.tsv"
    "$src/lol-level-palettes" "$extracted" "$out/emc.tsv"
    python3 "$src/monster_fx_flags.py" "$out/emc.tsv" "$out/fx.tsv"
    "$src/lol-monsters" --fx-alpha --background-zero \
        --fx-flags "$out/fx.tsv" --vga-shift2 --all \
        "$extracted" "$out/game-monsters" "$out/emc.tsv"

    # Empirical reference profiles and looping previews.
    python3 "$src/monster_reference_export.py" "$extracted" \
        "$out/reference-monsters" --skip-mismatched
    python3 "$src/monster_animation.py" "$out/reference-monsters" \
        "$out/animation-monsters" --duration "${MONSTER_FRAME_MS:-150}"
    python3 "$src/monster_compose.py" "$out/game-monsters" \
        "$src/monster-equipment-floppy.tsv" "$src/monster-catalog-floppy.tsv" "$out/equipment"
    python3 "$src/monster_full_catalog.py" "$out/game-monsters" \
        "$out/reference-monsters" "$out/full-monsters" --equipment "$out/equipment"
    python3 "$src/monster_atlas.py" "$out/game-monsters" "$out/monster-atlas.png" \
        --frame best --unique none --report "$out/monster-atlas.tsv"
fi

# The complete SHP resource index scans all kinds of graphics, so only build
# it for the full export, not for selective jobs.
if (( all )); then "$src/lol-shp-audit" "$extracted" > "$out/shp-audit.tsv"; fi
printf '\nЭкспорт завершён. Результаты: output/\n'
