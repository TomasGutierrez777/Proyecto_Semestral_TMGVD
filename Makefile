CXX ?= g++
CXXFLAGS ?= -O3 -Wall -Wextra -Wpedantic
BUILD_DIR ?= build

all: $(BUILD_DIR)/avance $(BUILD_DIR)/leer_hora $(BUILD_DIR)/clasificar

$(BUILD_DIR)/avance: src/experimentos.cpp src/sketches.hpp src/estado_sketch.hpp src/orden_externo.hpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -fopenmp $< -o "$@" $(LDFLAGS)

.PHONY: all

$(BUILD_DIR)/leer_hora: src/leer_hora.cpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< -o "$@" $(LDFLAGS)

$(BUILD_DIR)/clasificar: src/clasificar.cpp src/grupos.hpp src/orden_externo.hpp
	mkdir -p "$(BUILD_DIR)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< -o "$@" $(LDFLAGS)
