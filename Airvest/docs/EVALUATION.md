# Evaluation

Recorded runs in the supplied final tests archive:

| Metric | Final agent | Conversation |
|---|---:|---:|
| Successful requests | 40/40 | 40/40 |
| Mean latency | 3.810 s | 3.467 s |
| Total tokens | 623,369 | 579,359 |
| Tool calls | 54 | 43 |
| LLM calls (recorded generation counter) | 79 | 71 |
| Estimated cost | $0.51315 | $0.47969 |

Sources: `tests/final_evaluation/20261214_124749/results.json` and `tests/conversation_evaluation/20261214_125807/results.json`. Cost assumptions are $0.75/million input tokens and $4.50/million output tokens; not verified billing. Final agent median latency 3.850 s, maximum 7.642 s, three fast-path requests. Conversation evaluation completed ten conversations.

The final agent suite covers ranking (6), comparisons (5), historical analytics (5), forecasts (4), explainability (5), availability (5), ambiguity (5) and hallucination robustness (5). All 40 factual-accuracy rubric fields are unfilled in the supplied final result. HTTP success is not factual accuracy; no validated accuracy percentage is claimed. Manual scoring and independent numerical ground truth remain useful future evaluation work.

Static Python compilation succeeded during final review. Standalone agent service, search, resolution, argument, coverage, availability, metric consistency, fast-path and verifier test scripts ran successfully. Artifact tests use unittest and should be invoked explicitly. Full unittest discovery in the review environment failed on four database/configuration-dependent imports; it also does not execute all standalone script entry points. The developer reported successful local frontend build and manual integration checks, including all 12 persistence/UX checks. Clean-install, load and production security tests were not performed.

Run from backend: `python -m unittest tests.test_artifacts`; `python -m tests.test_agent_service`; `python -m tests.test_fast_path`. Other standalone test modules follow the same pattern. Database-dependent tests require ingested data and a completed analysis snapshot. To rerun recorded evaluations, start the API with debug enabled explicitly and run `python -m tests.run_final_evaluation` or `python -m tests.run_conv_eval`. These incur API costs. Keep debug disabled for normal use.
