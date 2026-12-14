# Limitations and future work

- Screening scores are heuristic, peer-relative and sensitive to chosen metrics and weights. They are not ROI, project cost estimates or investment recommendations.
- True unmet demand, runway utilization and terminal capacity are not directly measured. Delay and load indicators are proxies, not proof of infrastructure causality.
- Direct airport-code joins, reporting-carrier coverage, partial months and source revisions limit completeness. Forecast validation is short-horizon and retrospective.
- Stored rankings and live analytics can use different data vintages. Snapshot hashes do not fingerprint raw source files.
- Regex guards and optional model verification do not guarantee semantic correctness. English phrasing and airport ambiguity handling are limited. The final evaluation has no completed accuracy rubric.
- LocalStorage is browser-local, quota-limited and not a secure multi-user store. No authentication, rate limiting or production deployment hardening is implemented.
- The API reads agent environment flags before the lazy LLM client loads dotenv. Export flags explicitly or initialize dotenv before reading them. The database Compose port should be bound to loopback for local-only use.
- Most Python dependencies are not pinned. Preserve a tested environment lock and frontend lockfile. Raw inputs must be archived separately for reproducibility. Clean installation is not yet independently verified.
- Vite reports a large chunk warning; lazy chart loading and code splitting are potential future optimizations.
