#pragma once
#include "sketches.hpp"

namespace tmgvd {
// Los k hashes distintos más pequeños, en orden. La primera comparación descarta
// la gran mayoría de las inserciones cuando el sketch ya está lleno.
class KMV {
public:
    explicit KMV(std::size_t k) : k_(k) {
        if (k < 2) throw std::invalid_argument("KMV requiere k >= 2");
        hashes_.reserve(k);
    }
    KMV(const KMV& otro) : k_(otro.k_), truncado_(otro.truncado_) {
        hashes_.reserve(k_);
        hashes_.assign(otro.hashes_.begin(), otro.hashes_.end());
    }
    void limpiar() { hashes_.clear(); truncado_ = false; }
    void insertar(std::uint64_t hash) {
        if (hashes_.size() == k_ && hash > hashes_.back()) { truncado_ = true; return; }
        auto pos = std::lower_bound(hashes_.begin(), hashes_.end(), hash);
        if (pos != hashes_.end() && *pos == hash) return;
        if (hashes_.size() == k_) {
            std::move_backward(pos, hashes_.end()-1, hashes_.end());
            *pos = hash;
            truncado_ = true;
        } else {
            hashes_.insert(pos, hash);
        }
    }
    void unir(const KMV& otro) {
        if (k_ != otro.k_) throw std::invalid_argument("Presupuestos KMV incompatibles");
        for (auto h : otro.hashes_) insertar(h);
        truncado_ |= otro.truncado_;
    }
    void guardar(std::ostream& out) const {
        guardar_entero(out, hashes_.size(), 4);
        guardar_entero(out, truncado_, 1);
        for (auto h : hashes_) guardar_entero(out, h, 8);
    }
    void cargar(std::istream& in) {
        const auto n = cargar_entero(in, 4);
        const auto truncado = cargar_entero(in, 1);
        if (n > k_ || truncado > 1 || (truncado && n != k_)) throw std::runtime_error("Estado KMV inválido");
        hashes_.resize(n);
        truncado_ = truncado;
        for (auto& h : hashes_) h = cargar_entero(in, 8);
        if (std::adjacent_find(hashes_.begin(), hashes_.end(), std::greater_equal<std::uint64_t>()) != hashes_.end()) {
            throw std::runtime_error("Hashes KMV fuera de orden");
        }
    }
    bool mismo_estado(const KMV& otro) const {
        return truncado_ == otro.truncado_ && hashes_ == otro.hashes_;
    }
    double cardinalidad() const {
        if (!truncado_) return hashes_.size();
        return (k_ - 1) * std::ldexp(1.0L, 64) / (1.0L + hashes_.back());
    }
    EstimacionConjunta comparar(const KMV& otro) const {
        auto total = *this;
        total.unir(otro);
        if (total.hashes_.empty()) return {1, 0};
        std::size_t comunes = 0;
        for (auto h : total.hashes_) {
            comunes += std::binary_search(hashes_.begin(), hashes_.end(), h)
                    && std::binary_search(otro.hashes_.begin(), otro.hashes_.end(), h);
        }
        double j = double(comunes) / total.hashes_.size();
        return {j, j * total.cardinalidad()};
    }
private:
    std::size_t k_;
    std::vector<std::uint64_t> hashes_;
    bool truncado_ = false;
};
}
