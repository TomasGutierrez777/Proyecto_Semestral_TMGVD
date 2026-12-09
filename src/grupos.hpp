#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/resource.h>

namespace grupos {
using Id = std::uint64_t;
constexpr unsigned N = 8;
constexpr std::array<std::string_view,N> nombres = {
    "hasta_2017","2018_2019","2020","2021","2022","2023","2024_enero_febrero","2024_marzo"
};
constexpr std::array<std::string_view,N-1> fechas = {
    "2018-01-01","2020-01-01","2021-01-01","2022-01-01","2023-01-01","2024-01-01","2024-03-01"
};
constexpr std::array<Id,N-1> cortes = {
    115891059,231158333,325891372,443443448,584019447,737654725,765449428
};
template<class T, class V> unsigned periodo(const T& limites, const V& valor) {
    return std::upper_bound(limites.begin(),limites.end(),valor) - limites.begin();
}
inline Id entero(const unsigned char* b, unsigned n) {
    Id v=0;
    while(n) v=(v<<8) | b[--n];
    return v;
}
// En Linux VmHWM corresponde a esta imagen ejecutable. ru_maxrss puede incluir
// la memoria que el hijo heredó de Python entre fork y exec.
inline long pico_rss_kib() {
    std::ifstream status("/proc/self/status");
    std::string linea;
    while (std::getline(status, linea)) {
        if (linea.rfind("VmHWM:", 0) == 0) return std::stol(linea.substr(6));
    }
    rusage uso{};
    if (getrusage(RUSAGE_SELF, &uso) != 0) throw std::runtime_error("No se pudo medir la RAM");
    return uso.ru_maxrss;
}
inline std::ofstream escribir_archivo(const std::string& ruta) {
    std::ofstream f;
    f.exceptions(std::ios::badbit|std::ios::failbit);
    f.open(ruta,std::ios::binary);
    f<<std::setprecision(12);
    return f;
}
}
