#include "grupos.hpp"
#include "orden_externo.hpp"
#include <charconv>
#include <filesystem>
#include <iostream>
#include <unordered_map>
#include <vector>

using namespace grupos;
namespace fs=std::filesystem;

struct Ficha { unsigned char grupo, fuente; bool observado=false; };
// Menor índice = mayor prioridad. Los empates conservan el período más antiguo.
const std::vector<std::string> fuentes = {
    "github_metadatos","gh_archive_metadatos","gh_archive_evento_creacion",
    "powerset_por_id","huggingface_40m_por_nombre","huggingface_3_estrellas_por_nombre",
    "clickhouse_por_nombre","estimado_por_id"
};
using Indice=std::unordered_map<Id,Ficha>;

void agregar(Indice& indice, Id id, unsigned grupo, unsigned fuente) {
    Ficha ficha{static_cast<unsigned char>(grupo),static_cast<unsigned char>(fuente)};
    auto [pos,nuevo]=indice.try_emplace(id,ficha);
    auto& anterior=pos->second;
    if (!nuevo && (fuente<anterior.fuente || (fuente==anterior.fuente && grupo<anterior.grupo))) anterior=ficha;
}

Id leer_id(std::string_view texto) {
    Id valor = 0;
    const auto fin = texto.data() + texto.size();
    const auto res = std::from_chars(texto.data(), fin, valor);
    if (res.ec != std::errc{} || res.ptr != fin || valor == 0) {
        throw std::runtime_error("Identificador inválido en catálogo");
    }
    return valor;
}

bool fecha_iso(const std::string& s) {
    if (s.size() != 10 || s[4] != '-' || s[7] != '-') return false;
    for (std::size_t i=0; i<s.size(); ++i) {
        if (i != 4 && i != 7 && (s[i] < '0' || s[i] > '9')) return false;
    }
    unsigned mes = std::stoul(s.substr(5,2)), dia = std::stoul(s.substr(8,2)), anio = std::stoul(s.substr(0,4));
    const bool bisiesto = anio % 4 == 0 && (anio % 100 != 0 || anio % 400 == 0);
    const unsigned dias[] = {0,31,28u+bisiesto,31,30,31,30,31,31,30,31,30,31};
    return anio > 0 && mes > 0 && mes <= 12 && dia > 0 && dia <= dias[mes];
}

template<class F> void leer_csv(std::istream& f,F visitar) {
    std::string linea;
    while(std::getline(f,linea)) {
        if (!linea.empty() && linea.back()=='\r') linea.pop_back();
        const auto a=linea.find(','), b=linea.find(',',a+1);
        if (a==linea.npos || b==linea.npos) throw std::runtime_error("Fila inválida en catálogo");
        visitar(leer_id(std::string_view(linea).substr(0,a)),linea.substr(a+1,b-a-1),linea.substr(b+1));
    }
    if (f.bad()) throw std::runtime_error("No se pudo leer el catálogo completo");
}

int main(int argc,char** argv) try {
    if(argc<3) throw std::invalid_argument("Uso: clasificar salida carpeta_hora... < catalogos.csv");
    const fs::path salida=argv[1];
    Indice indice;
    const auto fin_ventana = fs::path(argv[argc-1]).filename().string().substr(0,10);
    // El catálogo admite una etiqueta de período o una fecha ISO.
    leer_csv(std::cin,[&](Id id,const std::string& etiqueta,const std::string& fuente){
        const auto g=std::find(nombres.begin(),nombres.end(),etiqueta), fin=nombres.end();
        const auto s=std::find(fuentes.begin(),fuentes.end(),fuente);
        bool fecha=fecha_iso(etiqueta);
        if((g==fin && !fecha) || s==fuentes.end()) throw std::runtime_error("Etiqueta o fuente desconocida: "+fuente+"/"+etiqueta);
        if(fecha && etiqueta>fin_ventana) return;
        if(s!=fuentes.end()-1) agregar(indice,id,fecha?periodo(fechas,std::string_view(etiqueta)):unsigned(g-nombres.begin()),s-fuentes.begin());
    });
    for(int i=2;i<argc;++i) {
        std::ifstream f(fs::path(argv[i])/"fechas.csv");
        if(!f) throw std::runtime_error("Faltan metadatos de una hora");
        leer_csv(f,[&](Id id,const std::string& fecha,const std::string& tipo){
            if(!fecha_iso(fecha) || (tipo!="0" && tipo!="1")) throw std::runtime_error("Evidencia de creación inválida");
            agregar(indice,id,periodo(fechas,std::string_view(fecha)),tipo=="0"?1:2);
        });
    }
    auto cobertura=escribir_archivo((salida/"cobertura.csv").string());
    cobertura<<"grupo,fuente,repositorios,eventos\n";
    using Conteo=std::array<std::array<Id,8>,N>;
    Conteo repos{},eventos{};
    std::string anterior;
    std::ofstream diario;
    for(int i=2;i<argc;++i) {
        fs::path carpeta=argv[i];
        const auto clave=carpeta.filename().string();
        const auto dia=clave.substr(0,10);
        if(dia!=anterior) {
            if(!anterior.empty()) diario.close();
            diario=escribir_archivo((salida/(dia+".bin")).string());
            anterior=dia;
        }
        tmgvd::Lector<std::array<unsigned char,20>> entrada(carpeta/"eventos.bin");
        std::array<unsigned char,20> fila;
        while(entrada.leer(fila)) {
            const auto repo=entero(fila.data(),8);
            auto pos=indice.find(repo);
            if(pos==indice.end()) pos=indice.emplace(repo,Ficha{static_cast<unsigned char>(periodo(cortes,repo)),7}).first;
            auto& ficha=pos->second;
            if (!ficha.observado) { ++repos[ficha.grupo][ficha.fuente]; ficha.observado=true; }
            ++eventos[ficha.grupo][ficha.fuente];
            diario.write(reinterpret_cast<const char*>(fila.data()+8),8);
            diario.put(static_cast<char>(ficha.grupo+(ficha.fuente==7?8:0)));
        }
    }
    diario.close();
    for (unsigned g=0;g<N;++g) for(unsigned s=0;s<fuentes.size();++s)
        cobertura<<nombres[g]<<','<<fuentes[s]<<','<<repos[g][s]<<','<<eventos[g][s]<<'\n';
    // Una fila por repo permite auditar los cruces y reutilizar el catálogo fuera del experimento.
    std::vector<Id> observados;
    for(const auto& [id,ficha]:indice) if(ficha.observado) observados.push_back(id);
    std::sort(observados.begin(),observados.end());
    auto catalogo=escribir_archivo((salida/"catalogo.csv").string());
    catalogo<<"repo_id,periodo_creacion,fuente_periodo\n";
    std::array<std::array<Id,N>,N> aciertos{};
    for(Id id:observados) {
        const auto& ficha=indice.at(id);
        catalogo<<id<<','<<nombres[ficha.grupo]<<','<<fuentes[ficha.fuente]<<'\n';
        if(ficha.fuente!=7) ++aciertos[ficha.grupo][periodo(cortes,id)];
    }
    catalogo.close();
    auto val=escribir_archivo((salida/"validacion_id.csv").string());
    val<<"grupo_documentado,grupo_por_id,repositorios\n";
    for(unsigned a=0;a<N;++a) for(unsigned b=0;b<N;++b)
        val<<nombres[a]<<','<<nombres[b]<<','<<aciertos[a][b]<<'\n';
    val.close();
    cobertura.close();
    auto pico=escribir_archivo((salida/"rss_clasificar").string());
    pico<<pico_rss_kib()<<'\n';
    pico.close();
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
