// chan_model.cpp - Kanalmodell fuer Systemschleifen (AP-40), Beschreibung in chan_model.h
#include "chan_model.h"

#include <cmath>
#include <stdexcept>

static inline uint64_t rotl64(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }

static uint64_t splitmix(uint64_t& x) {
    uint64_t z = (x += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

ChanModel::ChanModel(const ChanCfg& c) : c_(c) {
    if (c_.delay < 0.0)
        throw std::runtime_error("chan_model: delay < 0");
    d_int_ = int(std::floor(c_.delay));
    double f = c_.delay - d_int_;
    frac_ = (f > 1e-12);
    if (frac_) {
        int L = c_.frac_taps;
        if (L < 4 || (L & 1))
            throw std::runtime_error("chan_model: frac_taps muss gerade und >= 4 sein");
        if (c_.delay < L / 2)
            throw std::runtime_error("chan_model: Bruchteil-Verzoegerung braucht delay >= frac_taps/2");
        // y = sum_{j=-L/2+1}^{L/2} x[n - d_int - j] * sinc(j - f) * win
        frac_h_.resize(L);
        double sum = 0.0;
        const double pi = 3.14159265358979323846;
        for (int i = 0; i < L; ++i) {
            int j = i - L / 2 + 1;
            double t = j - f;
            double s = (std::fabs(t) < 1e-12) ? 1.0 : std::sin(pi * t) / (pi * t);
            double u = (t + L / 2.0) / L;            // 0...1 ueber die Fensterbreite
            double w = 0.42 - 0.5 * std::cos(2 * pi * u) + 0.08 * std::cos(4 * pi * u);
            frac_h_[i] = s * w;
            sum += frac_h_[i];
        }
        for (double& v : frac_h_) v /= sum;
    }
    size_t need = size_t(d_int_) + size_t(c_.frac_taps) + 8;
    hist_.assign(need, std::complex<double>(0.0, 0.0));
    if (c_.taps.empty())
        c_.taps.push_back(std::complex<double>(1.0, 0.0));
    mp_hist_.assign(c_.taps.size(), std::complex<double>(0.0, 0.0));
    uint64_t sd = c_.seed ? c_.seed : 0x1234567ull;
    for (int i = 0; i < 4; ++i) s_[i] = splitmix(sd);
}

uint64_t ChanModel::next_u64() {
    const uint64_t result = rotl64(s_[1] * 5, 7) * 9;
    const uint64_t t = s_[1] << 17;
    s_[2] ^= s_[0];
    s_[3] ^= s_[1];
    s_[1] ^= s_[2];
    s_[0] ^= s_[3];
    s_[2] ^= t;
    s_[3] = rotl64(s_[3], 45);
    return result;
}

double ChanModel::gauss() {
    if (have_spare_) {
        have_spare_ = false;
        return spare_;
    }
    double u1, u2;
    do {
        u1 = (next_u64() >> 11) * (1.0 / 9007199254740992.0);
    } while (u1 <= 0.0);
    u2 = (next_u64() >> 11) * (1.0 / 9007199254740992.0);
    double r = std::sqrt(-2.0 * std::log(u1));
    double a = 2.0 * 3.14159265358979323846 * u2;
    spare_ = r * std::sin(a);
    have_spare_ = true;
    return r * std::cos(a);
}

std::complex<double> ChanModel::step(std::complex<double> x) {
    // Mehrwegekanal
    mp_pos_ = (mp_pos_ + mp_hist_.size() - 1) % mp_hist_.size();
    mp_hist_[mp_pos_] = x;
    std::complex<double> v(0.0, 0.0);
    for (size_t i = 0; i < c_.taps.size(); ++i)
        v += c_.taps[i] * mp_hist_[(mp_pos_ + i) % mp_hist_.size()];
    // Verzoegerungslinie: hist_[pos_] = juengster Wert, hist_[(pos_+m) % N] = Wert vor m Abtastwerten
    size_t N = hist_.size();
    pos_ = (pos_ + N - 1) % N;
    hist_[pos_] = v;
    std::complex<double> d(0.0, 0.0);
    if (!frac_) {
        d = hist_[(pos_ + size_t(d_int_)) % N];
    } else {
        int L = c_.frac_taps;
        for (int i = 0; i < L; ++i) {
            int j = i - L / 2 + 1;
            int m = d_int_ + j;                      // >= 0, da delay >= L/2
            d += frac_h_[i] * hist_[(pos_ + size_t(m)) % N];
        }
    }
    double ph = c_.phase0 + c_.cfo * double(n_);
    std::complex<double> s = c_.gain * d * std::complex<double>(std::cos(ph), std::sin(ph));
    std::complex<double> w(0.0, 0.0);
    if (c_.noise_sigma > 0.0) {
        double sg = c_.noise_sigma / std::sqrt(2.0);
        double a = gauss();
        double b = gauss();
        w = std::complex<double>(sg * a, sg * b);
    }
    p_sig_ += std::norm(s);
    p_noise_ += std::norm(w);
    ++n_;
    return s + w;
}

// H/platform/platform_simulation.c:137-156 (USE_GSM_MULTIPATH), 18 Abgriffe
std::vector<std::complex<double>> gsm_tu12c1_taps() {
    static const double t[18][2] = {
        {0.0010, 0.0013},   {0.0020, 0.0079},   {-0.0092, -0.0218}, {0.0111, 0.0325},
        {-0.0154, -0.0500}, {0.0226, 0.0807},   {-0.0373, -0.1543}, {0.1526, 0.9226},
        {0.8225, 0.4973},   {-0.0054, -0.0771}, {0.0166, 0.0542},   {-0.0130, -0.0359},
        {0.0098, 0.0238},   {-0.0072, -0.0154}, {0.0052, 0.0095},   {-0.0035, -0.0054},
        {-0.0012, -0.0006}, {0.0000, 0.0000}};
    std::vector<std::complex<double>> v;
    for (auto& p : t) v.push_back(std::complex<double>(p[0], p[1]));
    return v;
}
