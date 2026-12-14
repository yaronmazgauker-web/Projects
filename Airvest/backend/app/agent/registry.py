from pydantic import ValidationError

from app.agent import schemas as s


TOOLS = {
    "search_airports": (
        s.Search,
        (
            "Resolve an airport's code from its name, city, "
            "code, or region. Use when airport identification "
            "is ambiguous or unknown. Search for one airport "
            "at a time. Use query for the city/name and state for a US state "
            "name or postal code (e.g. query=Portland, state=OR). "
            "Region is a Census region, not a state. Do not use rankings "
            "to resolve identity. Do not use when the user has already "
            "provided a valid airport code, unless another "
            "tool reports that the airport cannot be found."
        ),
    ),

    "rank_airports": (
        s.Rank,
        (
            "Rank airports using deterministic stored "
            "opportunity scores. Use for identifying top "
            "investment screening candidates nationally, "
            "regionally, or within selected states or hub "
            "groups. Supports overall, terminal, airfield, "
            "and air_service categories. Returns ranked "
            "airports, scores, airport metadata, enplanements, "
            "metric coverage, national and peer ranks, "
            "confidence scores, and confidence levels. "
            "Use terminal for terminal expansion questions. "
            "For analytical screening questions, follow with "
            "score explanations for the leading candidates. "
            "Scores belong to the stored analysis period "
            "and are relative to hub peer groups."
        ),
    ),

    "compare_airports": (
        s.Compare,
        (
            "Compare stored profiles, opportunity scores, "
            "raw features, and data quality for two to five "
            "airports. Use for general airport comparisons "
            "and comparisons of investment opportunity "
            "scores. Returns airport profiles and indicates "
            "whether the airports belong to the same hub "
            "peer group. This tool uses stored analysis "
            "results, not arbitrary historical periods. "
            "For detailed operational congestion comparisons, "
            "use analyze_congestion for each airport."
        ),
    ),

    "get_airport_profile": (
        s.AirportInput,
        (
            "Retrieve an airport's stored profile, metadata, "
            "raw analytical features, opportunity scores, "
            "coverage, ranks, and confidence scores. "
            "Use for a general overview of an airport "
            "or its stored analytical characteristics. "
            "Do not use merely to retrieve information "
            "already available from rank_airports or "
            "explain_airport_score."
        ),
    ),

    "explain_airport_score": (
        s.ScoreInput,
        (
            "Explain why an airport received its stored "
            "opportunity score. Returns the score summary, "
            "weighted metric contributions, raw metric "
            "values, normalized scores, effective weights, "
            "missing metrics, data coverage, confidence "
            "components, confidence warnings, and forecast "
            "validation information. For the overall category, "
            "also returns the individual category scoring "
            "details. Use as the primary tool for score "
            "explanations and general score reliability "
            "questions. Do not additionally call "
            "get_airport_confidence unless detailed "
            "sensitivity statistics are required. "
            "A high opportunity score represents stronger "
            "screening signals, not necessarily better "
            "operational performance."
        ),
    ),

    "get_airport_confidence": (
        s.ScoreInput,
        (
            "Retrieve detailed confidence and sensitivity "
            "analysis for an airport and scoring category. "
            "Includes confidence components, warnings, "
            "and ranking sensitivity statistics from "
            "weight perturbation analysis. Use for detailed "
            "questions about uncertainty, ranking stability, "
            "rank distributions, top-ranking frequency, "
            "or robustness under changing model weights. "
            "General confidence scores and components are "
            "already included in explain_airport_score. "
            "Confidence is a heuristic evidence score, "
            "not an investment success probability."
        ),
    ),

    "get_airport_traffic": (
        s.PeriodInput,
        (
            "Calculate observed airport traffic for a "
            "specified historical month range. Returns "
            "passenger enplanements, arriving passengers, "
            "domestic and international passenger traffic, "
            "available seats, seat load factor, departures, "
            "arrivals, passenger operations, cargo operations, "
            "and data coverage. Source: BTS T-100 Segment. "
            "Defaults to the stored analysis period when "
            "start and end are omitted. An explicit calendar "
            "year requires January through December. "
            "This tool does NOT provide flight distance "
            "distributions or long-haul percentages. "
            "For distance-based flight questions, use "
            "analyze_connectivity instead."
        ),
    ),

    "get_airport_growth": (
        s.PeriodInput,
        (
            "Calculate historical year-over-year growth "
            "for a specified month range compared with "
            "the equivalent period one year earlier. "
            "Returns passenger, seat supply, and operations "
            "growth, absolute changes, load factor changes, "
            "demand-supply growth gaps, and data coverage. "
            "Source: BTS T-100 Segment. "
            "Use for historical growth and trend questions. "
            "Defaults to the stored analysis period. "
            "Do not use for future forecasts. "
            "Demand-related growth metrics are already "
            "included in analyze_demand."
        ),
    ),

    "analyze_congestion": (
        s.PeriodInput,
        (
            "Analyze historical operational congestion "
            "proxies for an airport. Returns both departure "
            "and arrival delay rates, average delay minutes, "
            "scheduled and performed flights, cancellations, "
            "diversions, average taxi-out and taxi-in times, "
            "delay causes, cancellation causes, and metric "
            "coverage. Source: BTS On-Time Performance. "
            "Use for airport congestion, delays, taxi times, "
            "and operational pressure questions. "
            "For comparisons, call once for each airport "
            "using the same historical period. Consider "
            "both arrivals and departures. Do not infer "
            "greater congestion solely from absolute delay "
            "counts. These metrics are congestion proxies, "
            "not direct runway capacity measurements. "
            "Coverage is limited to reporting domestic "
            "carriers."
        ),
    ),

    "analyze_connectivity": (
        s.Connectivity,
        (
            "Analyze an airport's route network, destinations, "
            "airlines, route concentration, and flight "
            "distance distribution for a historical period. "
            "PRIMARY TOOL for questions about long-haul, "
            "medium-haul, short-haul, average flight distance, "
            "or percentages of passenger flights by distance. "
            "Returns flight_distances including "
            "long_haul_percentage, distance thresholds, "
            "passenger departure counts, valid-distance "
            "departures, excluded departures, and distance "
            "coverage. The default long-haul threshold "
            "is 2500 miles and can be overridden using "
            "long_haul_threshold. Passenger departures "
            "refer to departing passenger flights, not "
            "individual passenger counts. Includes scheduled "
            "and nonscheduled passenger services. "
            "Source: BTS T-100 Segment. "
            "For an explicit calendar year such as 2025, "
            "use start='2025-01' and end='2025-12'. "
            "Do not use get_airport_traffic or forecasts "
            "to answer flight distance questions."
        ),
    ),

    "analyze_demand": (
        s.Routes,
        (
            "Analyze observed passenger demand and "
            "potential demand-pressure indicators for "
            "an airport during a historical period. "
            "PRIMARY TOOL for unmet demand, demand pressure, "
            "seat utilization, high-load routes, and "
            "potential capacity constraint questions. "
            "Already includes passenger counts, available "
            "seats, seat load factor, unused seats, "
            "passenger growth, seat supply growth, "
            "demand-supply growth gaps, load factor changes, "
            "high-load routes, very-high-load routes, "
            "route-level pressure, and data coverage. "
            "Do not additionally call traffic, growth, "
            "or connectivity tools unless specific missing "
            "information is required. Source: BTS T-100 "
            "Segment. Defaults to the stored analysis "
            "period. Unmet demand is NOT directly measured. "
            "The returned indicators cannot establish "
            "or quantify unserved passengers or flights. "
            "Evaluate supporting and contrary evidence."
        ),
    ),

    "get_airport_forecast": (
        s.Forecast,
        (
            "Retrieve FAA Terminal Area Forecast projections "
            "for future airport passenger activity and "
            "flight operations. Supports a fiscal base year "
            "and forecast horizons expressed in years. "
            "Returns forecast projections, absolute growth, "
            "percentage growth, compound annual growth "
            "rates, data quality, and snapshot forecast "
            "validation information. Source: FAA TAF. "
            "Use for future growth and forecast questions, "
            "not historical traffic or flight distance "
            "questions. Defaults to the stored forecast "
            "base year and forecast version. Forecast "
            "validation covers one year of passenger data "
            "and does not establish long-term or operations "
            "forecast accuracy."
        ),
    ),

    "get_model_methodology": (
        s.Empty,
        (
            "Retrieve the scoring model's configuration "
            "and methodological limitations. Returns "
            "category weights, metric weights, normalization "
            "methods, minimum metric coverage, and minimum "
            "peer group size. Use when the user asks how "
            "the model works, how scores are calculated, "
            "or when scoring methodology is necessary "
            "and not already available from other tools. "
            "Opportunity scores are peer-relative screening "
            "indicators, not ROI, absolute infrastructure "
            "capacity, or investment success probabilities."
        ),
    ),
}


LIVE = {
    "get_airport_traffic",
    "get_airport_growth",
    "analyze_congestion",
    "analyze_connectivity",
    "analyze_demand",
    "get_airport_forecast",
}


class ToolRegistry:
    """
    Registry of tools available to the Airvest agent.

    Responsibilities:
    - Expose tool definitions to the LLM.
    - Validate tool arguments.
    - Execute registered tools.
    - Return standardized tool results.
    """

    def __init__(self, tools):
        self.tools = tools

    def definitions(self):
        """
        Return provider-independent function definitions.

        The LLM client is responsible for converting
        these definitions into the provider's format.
        """

        return [
            {
                "name": name,
                "description": description,
                "parameters": schema.model_json_schema(),
            }
            for name, (schema, description) in TOOLS.items()
        ]

    def execute(self, name, arguments):
        """
        Validate arguments and execute a registered tool.
        """

        if name not in TOOLS:
            return {
                "ok": False,
                "error": "unknown_tool",
            }

        try:
            schema = TOOLS[name][0]

            validated_arguments = schema.model_validate(
                arguments
            )

            tool_function = getattr(
                self.tools,
                name,
            )

            result = tool_function(
                **validated_arguments.model_dump()
            )

        except ValidationError as exc:
            return {
                "ok": False,
                "error": "invalid_arguments",
                "details": exc.errors(
                    include_url=False,
                    include_context=False,
                    include_input=False,
                ),
            }

        except (KeyError, LookupError):
            return {
                "ok": False,
                "error": "airport_or_data_not_found",
            }

        except ValueError as exc:
            return {
                "ok": False,
                "error": "invalid_request",
                "message": str(exc),
            }

        if name in LIVE:
            source = "live_database"

        elif name == "get_model_methodology":
            source = "configuration"

        else:
            source = "stored_analysis"

        return {
            "ok": True,
            "context": self.tools.context(),
            "source": source,
            "data": result,
        }