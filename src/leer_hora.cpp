// Lee JSONL descomprimido. El llamador comprueba también el CRC del gzip.
#include <boost/json/src.hpp>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <tuple>

namespace json = boost::json;
using Id = std::uint64_t;

const json::value& campo(const json::value& v, const char* clave) {
    static const json::value nulo;
    const auto* obj = v.if_object();
    const auto* valor = obj ? obj->if_contains(clave) : nullptr;
    return valor ? *valor : nulo;
}
Id id(const json::value& obj) {
    const auto& v = campo(obj, "id");
    if (v.is_uint64()) return v.as_uint64();
    return v.is_int64() && v.as_int64() > 0 ? static_cast<Id>(v.as_int64()) : 0;
}
std::string_view cadena(const json::value& v) {
    const auto* s = v.if_string();
    return s ? std::string_view(s->data(), s->size()) : std::string_view{};
}
void entero(std::ostream& out, Id n, unsigned bytes) {
    char buffer[8];
    for (unsigned i=0; i<bytes; ++i) { buffer[i]=static_cast<char>(n & 255); n >>= 8; }
    out.write(buffer, bytes);
}
int main(int argc, char** argv) try {
    if (argc != 5) throw std::runtime_error("Uso: leer_hora prefijo_utc hora_unix eventos.bin fechas.csv");
    const std::string prefijo = argv[1];
    const auto hora = std::stoul(argv[2]);
    std::ofstream bin, fechas;
    bin.exceptions(std::ios::failbit | std::ios::badbit);
    fechas.exceptions(std::ios::failbit | std::ios::badbit);
    bin.open(argv[3], std::ios::binary); fechas.open(argv[4]);
    std::ios::sync_with_stdio(false); std::cin.tie(nullptr);
    std::map<Id,std::pair<int,std::string>> evidencia;
    auto agregar = [&](Id repo, std::string_view fecha, int prioridad) {
        if (!repo || fecha.size()<10 || fecha.substr(0,10)>std::string_view(prefijo).substr(0,10)) return;
        auto valor = std::make_pair(prioridad,std::string(fecha.substr(0,10)));
        auto [it, nuevo]=evidencia.try_emplace(repo,valor);
        if (!nuevo && valor < it->second) it->second=valor;
    };
    std::string linea;
    Id total=0, bots=0, invalidos=0, incluidos=0;
    while (std::getline(std::cin,linea)) {
        ++total;
        // GH Archive emplea UTC en formato ISO. Una hora desplazada indica una entrada incorrecta.
        json::error_code error;
        json::monotonic_resource arena;
        auto evento=json::parse(linea,error,&arena);
        if (error) { ++invalidos; continue; }
        const auto repo=id(campo(evento,"repo"));
        const auto& actor=campo(evento,"actor");
        const auto fecha=cadena(campo(evento,"created_at"));
        const auto tipo=cadena(campo(evento,"type"));
        const auto& payload=campo(evento,"payload");
        if (fecha.size()!=20 || fecha.back()!='Z') { ++invalidos; continue; }
        if (fecha.substr(0,13)!=prefijo) throw std::runtime_error("Fecha fuera de la hora solicitada");
        if (tipo=="CreateEvent" && cadena(campo(payload,"ref_type"))=="repository") agregar(repo,fecha,1);
        auto metadatos=[&](const json::value& r){ agregar(id(r),cadena(campo(r,"created_at")),0); };
        metadatos(campo(payload,"forkee"));
        const auto& pr=campo(payload,"pull_request");
        metadatos(campo(campo(pr,"head"),"repo")); metadatos(campo(campo(pr,"base"),"repo"));
        auto login=cadena(campo(actor,"login"));
        if (!repo || !id(actor) || !campo(actor,"login").is_string()) { ++invalidos; continue; }
        if (login.size()>=5 && login.substr(login.size()-5)=="[bot]") { ++bots; continue; }
        entero(bin,repo,8); entero(bin,id(actor),8); entero(bin,hora,4); ++incluidos;
    }
    if (std::cin.bad()) throw std::runtime_error("Lectura incompleta");
    for (auto& [repo,valor]:evidencia) fechas<<repo<<','<<valor.second<<','<<valor.first<<'\n';
    fechas.close(); bin.close();
    std::cout<<total<<','<<bots<<','<<invalidos<<','<<incluidos<<'\n';
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
