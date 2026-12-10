#include "grupos.hpp"
#include "kmv.hpp"
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <sys/resource.h>
#include <unordered_map>
#include <vector>

using namespace grupos;
using namespace tmgvd;
namespace fs = std::filesystem;
using Reloj = std::chrono::steady_clock;
using Segundos = std::chrono::duration<double>;

// El bit g de la máscara vale uno si el usuario participó en el grupo g.
class Exacto {
public:
    void insertar(unsigned g, Id usuario) { usuarios_[usuario] |= 1u<<g; }
    void limpiar() { usuarios_.clear(); }
    void contar() {
        std::array<Id,1u<<N> frecuencia{};
        for (auto& [id,mask]: usuarios_) ++frecuencia[mask];
        for(unsigned a=0;a<N;++a) for(unsigned b=a;b<N;++b) {
            Id suma=0;
            auto bits=(1u<<a)|(1u<<b);
            for(unsigned mask=0;mask<frecuencia.size();++mask)
                if((mask&bits)==bits) suma+=frecuencia[mask];
            comunes_[a][b]=suma;
        }
    }
    Id global() const { return usuarios_.size(); }
    double cardinalidad(unsigned g) const { return comunes_[g][g]; }
    EstimacionConjunta comparar(unsigned a,unsigned b) const {
        double i=comunes_[a][b], u=cardinalidad(a)+cardinalidad(b)-i;
        return {u?i/u:1,i};
    }
private:
    std::unordered_map<Id,unsigned char> usuarios_;
    std::array<std::array<Id,N>,N> comunes_{};
};
template<class S> struct Grupos {
    std::vector<S> sketches;
    explicit Grupos(S prototipo) : sketches(N,prototipo) {}
    void insertar(unsigned g, Id usuario) { sketches[g].insertar(hash_usuario(usuario)); }
    void limpiar() { for(auto& s:sketches) s.limpiar(); }
    double cardinalidad(unsigned g) const { return sketches[g].cardinalidad(); }
    EstimacionConjunta comparar(unsigned a,unsigned b) const { return sketches[a].comparar(sketches[b]); }
    void contar() {}
};
std::string cabecera(const std::string& metodo,unsigned bytes) {
    return "TMGVD-grupos-v1 "+metodo+" "+std::to_string(bytes)+" "+std::to_string(semilla)+" "+std::to_string(N);
}
template<class S>
void guardar_dia(const fs::path& ruta,const Grupos<S>& dia,const std::string& formato,const std::string& catalogo) {
    auto archivo=escribir_archivo(ruta.string());
    archivo<<formato<<'\n'<<catalogo<<'\n';
    for(const auto& sketch:dia.sketches) sketch.guardar(archivo);
    archivo.close();
}
template<class S>
void cargar_dia(const fs::path& ruta,Grupos<S>& dia,const std::string& formato,std::string& catalogo) {
    std::ifstream archivo(ruta,std::ios::binary);
    std::string version;
    if(!std::getline(archivo,version) || version!=formato)
        throw std::runtime_error("Estado ausente o incompatible: "+ruta.string());
    std::string huella;
    if(!std::getline(archivo,huella) || huella.empty() || (!catalogo.empty() && catalogo!=huella))
        throw std::runtime_error("Los sketches usan catálogos de grupos incompatibles");
    catalogo=huella;
    for(auto& sketch:dia.sketches) sketch.cargar(archivo);
    if(archivo.peek()!=std::char_traits<char>::eof() || archivo.bad())
        throw std::runtime_error("Datos inesperados en "+ruta.string());
}
template<class S> void consultar(Grupos<S> acumulado,const std::vector<fs::path>& archivos,const std::string& formato) {
    auto dia=acumulado;
    std::string catalogo;
    for(const auto& archivo:archivos) {
        cargar_dia(archivo,dia,formato,catalogo);
        for(unsigned g=0;g<N;++g) acumulado.sketches[g].unir(dia.sketches[g]);
    }
    std::cout<<std::setprecision(12)<<"grupo_a,grupo_b,usuarios_a,usuarios_b,interseccion,jaccard\n";
    for(unsigned a=0;a<N;++a) for(unsigned b=a+1;b<N;++b) {
        auto par=acumulado.comparar(a,b);
        std::cout<<nombres[a]<<','<<nombres[b]<<','<<acumulado.cardinalidad(a)<<','<<acumulado.cardinalidad(b)
                 <<','<<par.interseccion<<','<<par.jaccard<<'\n';
    }
}
struct Salidas {
    fs::path destino;
    std::ofstream card,pares,uniones,recursos;
    explicit Salidas(const fs::path& d)
        :destino(d), card(escribir_archivo((d/"card.csv").string())),pares(escribir_archivo((d/"pares.csv").string())),
         uniones(escribir_archivo((d/"union.csv").string())),recursos(escribir_archivo((d/"recursos.csv").string())) {
        card<<"ventana,grupo,usuarios\n";
        pares<<"grupo_a,grupo_b,interseccion,jaccard,solo_a,solo_b\n";
        uniones<<"grupo,directo,unido,estado_igual\n";
        recursos<<"eventos,segundos_directo,segundos_diario,segundos_merge,segundos_consultas,segundos_total,rss_kib,usuarios_globales\n";
    }
    void cerrar() { card.close(); pares.close(); uniones.close(); recursos.close(); }
};
template<class S> void cardinalidades(Salidas& out,S& s,const std::string& ventana) {
    s.contar();
    for(unsigned g=0;g<N;++g) out.card<<ventana<<','<<nombres[g]<<','<<s.cardinalidad(g)<<'\n';
}
struct Registro { std::array<unsigned char,9> bytes; };
template<class S>
void evaluar(S modelo,Salidas& out,const std::vector<fs::path>& archivos,bool documentados,const std::string& formato) {
    const char* huella=std::getenv("TMGVD_CATALOGO_SHA256");
    std::string catalogo=huella?huella:"flujo-clasificado";
    S directo=std::move(modelo), dia=directo, unido=directo;
    std::vector<Registro> bloque(16384);
    double t_directo=0,t_diario=0,t_merge=0,t_consulta=0;
    Id n=0;
    if constexpr(!std::is_same_v<S,Exacto>) fs::create_directory(out.destino/"estados");
    const auto inicio=Reloj::now();
    for(const auto& ruta:archivos) {
        dia.limpiar();
        std::ifstream entrada(ruta,std::ios::binary);
        if(!entrada) throw std::runtime_error("Falta "+ruta.string());
        while(entrada) {
            entrada.read(reinterpret_cast<char*>(bloque.data()),bloque.size()*sizeof(Registro));
            if(entrada.bad() || entrada.gcount()%sizeof(Registro)) throw std::runtime_error("Binario incompleto");
            auto filas=static_cast<std::size_t>(entrada.gcount())/sizeof(Registro);
            auto actualizar=[&](S& s) {
                Id usados=0;
                for(std::size_t i=0;i<filas;++i) {
                    const auto& b=bloque[i].bytes;
                    if(b[8]>=2*N) throw std::runtime_error("Grupo inválido");
                    if(documentados && b[8]>=N) continue;
                    s.insertar(b[8]%N,entero(b.data(),8)); ++usados;
                }
                return usados;
            };
            auto t=Reloj::now();
            n+=actualizar(directo);
            auto mitad=Reloj::now();
            actualizar(dia);
            t_directo+=Segundos(mitad-t).count();
            t_diario+=Segundos(Reloj::now()-mitad).count();
        }
        if(!entrada.eof()) throw std::runtime_error("No se pudo completar la lectura");
        if constexpr(!std::is_same_v<S,Exacto>) {
            auto archivo=out.destino/"estados"/(ruta.stem().string()+".sketch");
            guardar_dia(archivo,dia,formato,catalogo);
            dia.limpiar();
            cargar_dia(archivo,dia,formato,catalogo);
            auto t=Reloj::now();
            for(unsigned g=0;g<N;++g) unido.sketches[g].unir(dia.sketches[g]);
            t_merge+=Segundos(Reloj::now()-t).count();
        }
        auto consulta=Reloj::now();
        cardinalidades(out,dia,ruta.stem().string());
        t_consulta+=Segundos(Reloj::now()-consulta).count();
    }
    auto consulta=Reloj::now();
    cardinalidades(out,directo,"total");
    if constexpr(!std::is_same_v<S,Exacto>) {
        for(unsigned g=0;g<N;++g) {
            bool igual=directo.sketches[g].mismo_estado(unido.sketches[g]);
            out.uniones<<nombres[g]<<','<<directo.cardinalidad(g)<<','<<unido.cardinalidad(g)<<','<<igual<<'\n';
            if(!igual) throw std::runtime_error("La unión diaria difiere del sketch directo");
        }
    }
    for(unsigned a=0;a<N;++a) for(unsigned b=a+1;b<N;++b) {
        auto e=directo.comparar(a,b);
        out.pares<<nombres[a]<<','<<nombres[b]<<','<<e.interseccion<<','<<e.jaccard<<','
                 <<std::max(0.,directo.cardinalidad(a)-e.interseccion)<<','
                 <<std::max(0.,directo.cardinalidad(b)-e.interseccion)<<'\n';
    }
    t_consulta+=Segundos(Reloj::now()-consulta).count();

    out.recursos<<n<<','<<t_directo<<','<<t_diario<<','<<t_merge<<','<<t_consulta<<','
                <<Segundos(Reloj::now()-inicio).count()<<','<<pico_rss_kib()<<',';
    if constexpr(std::is_same_v<S,Exacto>) out.recursos<<directo.global();
    out.recursos<<'\n';
}
int main(int argc,char** argv) try {
    if(argc<5) throw std::invalid_argument("Uso: evaluar_grupos metodo bytes salida dia.bin...");
    const bool solo_union=std::string(argv[1])=="--unir";
    std::string metodo=argv[solo_union?2:1];
    unsigned bytes=std::stoul(argv[solo_union?3:2]);
    std::vector<fs::path> archivos(argv+4,argv+argc);
    if(metodo=="Exacto" || metodo=="ExactoDocumentado") {
        if(solo_union) throw std::invalid_argument("Seleccione HLL, SetSketch o KMV para consultar estados");
        Salidas out(argv[3]);
        evaluar(Exacto{},out,archivos,metodo=="ExactoDocumentado","");
        out.cerrar();
        return 0;
    }
    if(bytes!=3072 && bytes!=12288) throw std::invalid_argument("Presupuesto desconocido");
    const auto formato=cabecera(metodo,bytes);
    auto ejecutar=[&](auto sketch) {
        if(solo_union) consultar(Grupos(sketch),archivos,formato);
        else {
            Salidas out(argv[3]);
            evaluar(Grupos(sketch),out,archivos,false,formato);
            out.cerrar();
        }
    };
    if(metodo=="HLL") ejecutar(HyperLogLog(bytes==3072?12:14));
    else if(metodo=="KMV") ejecutar(KMV(bytes/8));
    else if(metodo=="SetSketch") {
        ParametrosSetSketch parametros(bytes/2);
        Permutacion azar(parametros.m);
        ejecutar(SetSketch(parametros,azar));
    } else throw std::invalid_argument("Método desconocido");
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
