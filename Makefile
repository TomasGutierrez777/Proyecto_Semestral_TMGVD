CXX ?= g++
CXXFLAGS ?= -O3 -Wall -Wextra -Wpedantic
BUILD_DIR ?= build

all: final

.PHONY: all

$(BUILD_DIR)/leer_hora: src/leer_hora.cpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< -o "$@" $(LDFLAGS)

final: $(BUILD_DIR)/leer_hora $(BUILD_DIR)/clasificar $(BUILD_DIR)/evaluar_grupos

$(BUILD_DIR)/clasificar: src/clasificar.cpp src/grupos.hpp src/orden_externo.hpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< -o "$@" $(LDFLAGS)

$(BUILD_DIR)/evaluar_grupos: src/evaluar_grupos.cpp src/kmv.hpp src/sketches.hpp src/estado_sketch.hpp src/grupos.hpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< -o "$@" $(LDFLAGS)

.PHONY: final

prueba: final
	python3 src/prueba_final.py

.PHONY: prueba
