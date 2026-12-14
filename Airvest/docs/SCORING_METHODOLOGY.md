# Scoring methodology (v1.0.0)

The current window is 12 months, historical window 36 months and forecast horizon five years. Historical CAGR compares first and last annual windows across two years. Normalize metrics using hub-group midrank percentiles; selected positive-only growth/pressure metrics receive zero when nonpositive. Minimum peer count is 10; no national fallback. Eligible airports require complete current-period data and positive enplanements.

| Category | Metric | Weight |
|---|---|---:|
| Terminal | Historical passenger CAGR | 25% |
| Terminal | Forecast passenger CAGR | 25% |
| Terminal | Seat load factor | 20% |
| Terminal | Demand growth pressure | 15% |
| Terminal | High-load passenger share | 15% |
| Airfield | Average taxi-out minutes | 25% |
| Airfield | Operations CAGR | 20% |
| Airfield | Forecast commercial operations CAGR | 20% |
| Airfield | Departure delay rate | 20% |
| Airfield | Arrival delay rate | 15% |
| Air service | Seat load factor | 25% |
| Air service | Growing high-load passenger share | 25% |
| Air service | Passenger CAGR | 20% |
| Air service | Demand growth pressure | 20% |
| Air service | Destination growth | 10% |

For available normalized metrics x_i and configured weights w_i, coverage = 100 × sum(w_i); score = sum(w_i × x_i) / sum(w_i). Require at least 70% weighted coverage; 85% is the high-coverage threshold. Missing metrics are not zero. Overall = 0.50 terminal + 0.30 airfield + 0.20 air service; all three must be scored. Rankings compare peer-relative opportunity signals, not absolute capacity shortages.

Demand pressure is a proxy: positive passenger growth in excess of seat growth, floored at zero. High-load routes use an 85% threshold and minimum annual seat volume of 10,000 (scaled for shorter periods). On-time and route metric coverage thresholds are 90% and 80% respectively.

## Sensitivity and confidence

Monte Carlo samples alternative weights from Dirichlet distributions around baseline weights (default 1,000 iterations, seed 42, concentration 50). It tracks rank dispersion, top-ten frequency and scoring eligibility; scenario tests vary weights and coverage thresholds. These are conditional model stability tests, not demand simulations.

Confidence is a separate weighted heuristic: coverage 35%, peer reliability 15%, forecast reliability 20%, ranking stability 20%, scoring stability 10%. Peer reliability per metric = 100 × min(1, sqrt(peer count / 30)); combine by effective weights. Validated passenger forecast reliability = min(80, 100 × exp(-(airport APE + peer WAPE)/40)), with errors in percentage units. Unvalidated forecast = 40, missing required forecast = 0; nonapplicable components are excluded and remaining weights renormalized. Ranking stability = 100 × exp(-5 × relative rank standard deviation); scoring stability is percentage of simulations scored. Relative rank = (rank−1)/(eligible count−1). High confidence ≥85, moderate ≥70, otherwise low. No confidence is returned without sufficient stability evidence. Confidence is not a calibrated probability of investment success.
