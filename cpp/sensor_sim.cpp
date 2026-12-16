// sensor_sim: simulated household sensor firmware (C++17, stdlib only).
//
// Prints one JSON line per simulated minute: voltage, current, power
// factor and computed real/apparent power.  This stands in for a
// future isolated low-voltage sensing front-end (CT clamp + isolated
// ADC); it never touches real mains hardware.
//
// Usage: sensor_sim [samples] [seed]    (defaults: 60 samples, seed 2077)
#include <cmath>
#include <cstdio>
#include <random>
#include <string>

int main(int argc, char** argv) {
    int samples = 60;
    unsigned seed = 2077;
    if (argc > 1) samples = std::atoi(argv[1]);
    if (argc > 2) seed = static_cast<unsigned>(std::atoi(argv[2]));
    if (samples < 1) {
        std::fprintf(stderr, "usage: sensor_sim [samples] [seed]\n");
        return 2;
    }
    std::mt19937 rng(seed);
    std::uniform_real_distribution<double> noise(-4.0, 4.0);
    std::uniform_real_distribution<double> pf_noise(-0.05, 0.05);
    std::uniform_real_distribution<double> burst_roll(0.0, 1.0);
    std::uniform_real_distribution<double> burst_watts(900.0, 2100.0);
    double burst = 0.0;
    int burst_left = 0;

    for (int i = 0; i < samples; ++i) {
        double hour = (i / 60.0);
        double base = 55.0 + 320.0 * std::exp(-std::pow(hour - 7.0, 2) / 2.0)
                          + 620.0 * std::exp(-std::pow(hour - 19.0, 2) / 1.8);
        if (burst_left <= 0 && burst_roll(rng) < 0.012) {
            burst = burst_watts(rng);
            burst_left = 2 + int(rng() % 5);
        }
        double extra = 0.0;
        if (burst_left > 0) { extra = burst; burst_left--; }
        double power = base + extra + noise(rng) * 4.0;
        double voltage = 230.0 + noise(rng);
        double pf = 0.94 + pf_noise(rng);
        if (pf > 0.99) pf = 0.99;
        if (pf < 0.82) pf = 0.82;
        double current = power / (voltage * pf);
        double apparent = voltage * current;
        std::printf("{\"minute\":%d,\"voltage_v\":%.2f,\"current_a\":%.3f,"
                    "\"power_factor\":%.3f,\"real_power_w\":%.1f,\"apparent_power_va\":%.1f}\n",
                    i, voltage, current, pf, power, apparent);
    }
    return 0;
}
