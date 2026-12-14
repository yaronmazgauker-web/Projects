# Architecture

```mermaid
flowchart TD
  A[FAA and BTS public data] --> B[Download and ingestion]
  B --> C[(PostgreSQL raw and aggregate tables)]
  C --> D[Features and peer normalization]
  D --> E[Scoring and sensitivity]
  E --> F[Confidence and completed analysis snapshot]
  F --> G[Analytics repository]
  C --> H[Live analytics]
  G --> I[Validated tool registry]
  H --> I
  J[React chat and local storage] --> K[FastAPI chat endpoint]
  K --> L[Agent service and guards]
  L <--> M[OpenAI tool calling]
  L <--> I
  L --> N[Structured chart artifacts and answer]
  N --> J
```

The backend is a modular monolith: SQLAlchemy repositories, ingestion providers, analytics, scoring and agent orchestration have distinct responsibilities. PostgreSQL 17 stores route-month, airport-month and forecast records plus versioned analysis runs. A completed snapshot contains features, normalized metrics, category scores, sensitivity and forecast validation. Snapshot persistence checks airport universe, consistent period/model metadata and reproducibility of confidence. A hash covers serialized results, not source files. Computation uses repeatable-read isolation. Live analytics can reflect later data than a stored snapshot.

The chat endpoint accepts a question (up to 4,000 characters), up to 12 prior messages, and an optional gated debug flag. The agent uses a validated tool whitelist, per-request cache and bounded tool loop. Guards handle selected geographic filters, airport ambiguity, incomplete periods, unavailable metrics and specific numerical answers. A narrow standalone annual passenger/load-factor fast path avoids LLM calls when verification is disabled. Optional LLM verification adds latency and is not a correctness guarantee.

Successful tool evidence is transformed into allowlisted structured artifacts for rankings, comparisons, score breakdowns, forecasts and confidence. Recharts renders these values rather than parsing model prose. The React frontend retains conversations and responses in localStorage; only recent text history is sent back to the agent. This avoids server-side conversation state but does not provide cross-device sync or user isolation.

Tradeoffs: precomputed rankings reduce latency and keep comparisons consistent; live historical queries provide flexibility. A single service and database simplify local deployment. No distributed infrastructure is required for this prototype.
