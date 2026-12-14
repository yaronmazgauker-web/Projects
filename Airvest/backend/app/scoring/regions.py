US_REGIONS = {
    "new_england": (
        "CT", "ME", "MA", "NH", "RI", "VT",
    ),

    "middle_atlantic": (
        "NJ", "NY", "PA",
    ),

    "east_north_central": (
        "IL", "IN", "MI", "OH", "WI",
    ),

    "west_north_central": (
        "IA", "KS", "MN", "MO", "NE", "ND", "SD",
    ),

    "south_atlantic": (
        "DE", "DC", "FL", "GA", "MD",
        "NC", "SC", "VA", "WV",
    ),

    "east_south_central": (
        "AL", "KY", "MS", "TN",
    ),

    "west_south_central": (
        "AR", "LA", "OK", "TX",
    ),

    "mountain": (
        "AZ", "CO", "ID", "MT",
        "NV", "NM", "UT", "WY",
    ),

    "pacific": (
        "AK", "CA", "HI", "OR", "WA",
    ),
}


US_REGIONS.update({
    "northeast": (
        US_REGIONS["new_england"]
        + US_REGIONS["middle_atlantic"]
    ),

    "midwest": (
        US_REGIONS["east_north_central"]
        + US_REGIONS["west_north_central"]
    ),

    "south": (
        US_REGIONS["south_atlantic"]
        + US_REGIONS["east_south_central"]
        + US_REGIONS["west_south_central"]
    ),

    "west": (
        US_REGIONS["mountain"]
        + US_REGIONS["pacific"]
    ),
})


REGION_ALIASES = {
    "mid_atlantic": "middle_atlantic",
    "newengland": "new_england",
    "north_east": "northeast",
    "mid_west": "midwest",
}


def normalize_region_name(region):

    value = (
        str(region)
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )

    return REGION_ALIASES.get(value, value)


def get_region_states(region):

    normalized = normalize_region_name(region)

    if normalized not in US_REGIONS:
        raise ValueError(
            f"Unknown region: {region}. "
            f"Available regions: {', '.join(US_REGIONS)}"
        )

    return US_REGIONS[normalized]