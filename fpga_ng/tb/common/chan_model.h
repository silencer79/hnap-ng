// chan_model.h - Kanalmodell fuer Systemschleifen (AP-40, PLAN §3 AP-40 "tb/common/chan_model.*")
//
// Abtastwert fuer Abtastwert (ein Wert hinein, ein Wert heraus), komplex, Gleitkomma:
//   y[n] = gain * e^{j(phase0 + cfo*n)} * (h * x)(n - delay) + w[n]
//   - delay  Verzoegerung in Abtastwerten der Kanalrate, ganzzahlig oder mit Bruchteil. Der Bruchteil wird mit
//            einem gefensterten Sinc-Interpolator (frac_taps Abgriffe, Blackman-Fenster, Summe 1) gebildet;
//            dafuer muss delay >= frac_taps/2 sein (kausal). Ganzzahlige Verzoegerung ist exakt.
//   - h      optionaler Mehrwegekanal (FIR, komplexe Abgriffe; leer = {1}), z. B. der 18-Abgriff-Kanal
//            "GSM typical urban 12 tap scenario 1" aus H/platform/platform_simulation.c:129-168
//            (Konstante gsm_tu12c1_taps()).
//   - cfo    Frequenzversatz in rad je Abtastwert, phase0 Anfangsphase.
//   - w      komplexes weisses Gausssches Rauschen, E|w|^2 = noise_sigma^2 (je Komponente noise_sigma^2/2),
//            Zufallsfolge xoshiro256** mit seed (Box-Muller), unabhaengig vom Takt der Simulation.
// Quantisierung und Saettigung macht der Aufrufer.
#ifndef HNAP_CHAN_MODEL_H
#define HNAP_CHAN_MODEL_H

#include <complex>
#include <cstdint>
#include <vector>

struct ChanCfg {
    double delay = 0.0;
    double cfo = 0.0;
    double phase0 = 0.0;
    double gain = 1.0;
    double noise_sigma = 0.0;
    uint64_t seed = 1;
    std::vector<std::complex<double>> taps;
    int frac_taps = 32;
};

class ChanModel {
public:
    explicit ChanModel(const ChanCfg& c);
    std::complex<double> step(std::complex<double> x);
    uint64_t count() const { return n_; }
    const ChanCfg& cfg() const { return c_; }
    // Leistung der Eingangs- bzw. Signalanteile (ohne Rauschen) am Ausgang, Mittel ueber alle Abtastwerte
    double mean_out_signal_power() const { return n_ ? p_sig_ / double(n_) : 0.0; }
    double mean_noise_power() const { return n_ ? p_noise_ / double(n_) : 0.0; }

private:
    double gauss();
    uint64_t next_u64();
    ChanCfg c_;
    std::vector<std::complex<double>> hist_;      // nach dem Mehrwegekanal
    std::vector<std::complex<double>> mp_hist_;   // Eingang des Mehrwegekanals
    std::vector<double> frac_h_;
    int d_int_ = 0;
    bool frac_ = false;
    size_t pos_ = 0, mp_pos_ = 0;
    uint64_t n_ = 0;
    uint64_t s_[4];
    bool have_spare_ = false;
    double spare_ = 0.0;
    double p_sig_ = 0.0, p_noise_ = 0.0;
};

std::vector<std::complex<double>> gsm_tu12c1_taps();

#endif
