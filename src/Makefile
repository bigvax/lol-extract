CXX = g++
CXXFLAGS = -std=c++17 -O2 -Wall -Wextra -Wpedantic
all: lol-extract lol-shapes lol-items lol-export lol-monsters lol-emc lol-shp-audit lol-level-palettes lol-effect-tables lol-monster-probe
lol-extract: main.cpp
	$(CXX) $(CXXFLAGS) $< -o $@
lol-shapes: shapes.cpp main.cpp monster_recolor.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)
clean:
	rm -f lol-extract lol-shapes lol-items lol-export lol-monsters lol-emc lol-shp-audit lol-level-palettes lol-effect-tables lol-monster-probe
.PHONY: all clean

lol-items: items.cpp main.cpp
	$(CXX) $(CXXFLAGS) $< -o $@

lol-export: export.cpp shapes.cpp main.cpp monster_recolor.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)

lol-monsters: monsters.cpp shapes.cpp main.cpp monster_recolor.hpp level_overlay.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)

lol-emc: emc.cpp main.cpp
	$(CXX) $(CXXFLAGS) $< -o $@

lol-shp-audit: shp_audit.cpp shapes.cpp main.cpp monster_recolor.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)

lol-level-palettes: level_palettes.cpp shapes.cpp main.cpp monster_recolor.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)

lol-effect-tables: effect_tables.cpp shapes.cpp main.cpp monster_recolor.hpp level_overlay.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)

lol-monster-probe: monster_probe.cpp shapes.cpp main.cpp monster_recolor.hpp
	$(CXX) $(CXXFLAGS) $(shell pkg-config --cflags libpng libwebp) $< -o $@ $(shell pkg-config --libs libpng libwebp)
