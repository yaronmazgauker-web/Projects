# Data sources

| Source | Use |
|---|---|
| FAA NPIAS 2025–2029 Appendix A | Airport universe, location, ownership, service level and hub group |
| BTS T-100 domestic and international segment, all carriers | Observed passengers, seats, performed departures, distance and route connectivity |
| BTS Reporting Carrier On-Time Performance | Domestic reporting-carrier delays, taxi times, cancellations and delay causes |
| FAA Terminal Area Forecast, 2025 release | Fiscal-year passenger and operations forecasts |

Reference analysis uses October 2025–September 2026 and historical data beginning in 2023. The 2026 calendar year is partial in that snapshot. FAA fiscal years run October–September. The airport universe is selected by commercial service status, not ownership. Direct airport-code joins can miss or misidentify historical aliases; no comprehensive crosswalk is implemented.

Ingestion scripts validate and aggregate public records into database tables. Raw downloads are excluded from Git. T-100 passenger and cargo service classes are distinguished; On-Time reporting is not all airport traffic. Month coverage and valid-record coverage are distinct. Passenger totals refer to observed traffic, not all potential demand. Seat load is passengers divided by available seats, not terminal or runway utilization.

FAA forecast growth is computed from FAA baseline and forecast values, not silently rebased to BTS actuals. Passenger forecast validation compares FY2026 observations with the FAA estimate; this is a one-year retrospective check, not independent long-horizon validation. Operations forecasts are not similarly validated.

Official portals: https://www.faa.gov/airports/planning_capacity/npias ; https://www.transtats.bts.gov/ ; https://www.faa.gov/data_research/aviation/taf . The exact TAF archive must be supplied separately. Public sources may revise records or change download interfaces.
