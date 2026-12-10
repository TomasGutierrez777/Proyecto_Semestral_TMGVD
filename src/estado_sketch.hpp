#pragma once
#include <cstdint>
#include <istream>
#include <ostream>
#include <stdexcept>

namespace tmgvd {
// Formato little-endian independiente de la representación nativa del equipo.
inline void guardar_entero(std::ostream& out, std::uint64_t valor, unsigned bytes) {
    for (unsigned i=0; i<bytes; ++i) {
        out.put(static_cast<char>(valor & 255));
        valor >>= 8;
    }
}
inline std::uint64_t cargar_entero(std::istream& in, unsigned bytes) {
    std::uint64_t valor=0;
    for (unsigned i=0; i<bytes; ++i) {
        int octeto=in.get();
        if(octeto==std::char_traits<char>::eof()) throw std::runtime_error("Estado de sketch incompleto");
        valor |= std::uint64_t(octeto) << (8*i);
    }
    return valor;
}
}
