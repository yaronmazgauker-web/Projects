from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r'^[A-Za-z0-9]{3}$')]
Month = Annotated[str, StringConstraints(pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$')]
Category = Literal['overall','terminal','airfield','air_service']
class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
class Empty(Input): pass
class Search(Input):
    query: str = Field(default='', max_length=100)
    region: str | None = None
    state: str | None = Field(None, max_length=60, description="US state name or postal code; not a region")
    limit: int = Field(10, ge=1, le=50)
class AirportInput(Input):
    airport_code: Code
class ScoreInput(AirportInput):
    category: Category = 'overall'
class Rank(Input):
    category: Category = 'overall'
    region: str | None = None
    states: list[str] | None = Field(None, max_length=60)
    hub_types: list[Literal['L','M','S','N','Unclassified']] | None = None
    min_enplanements: int | None = Field(None, ge=0)
    max_enplanements: int | None = Field(None, ge=0)
    min_coverage_pct: float | None = Field(None, ge=0, le=100)
    min_score: float | None = Field(None, ge=0, le=100)
    limit: int = Field(10, ge=1, le=50)
    @model_validator(mode='after')
    def bounds(self):
        if self.min_enplanements is not None and self.max_enplanements is not None and self.min_enplanements > self.max_enplanements: raise ValueError('Invalid enplanement bounds')
        return self
class Compare(Input):
    airport_codes: list[Code] = Field(min_length=2,max_length=5)
    category: Category = 'overall'
    @model_validator(mode='after')
    def distinct(self):
        if len(set(self.airport_codes)) != len(self.airport_codes): raise ValueError('Duplicate airport codes')
        return self
class PeriodInput(AirportInput):
    start: Month | None = None
    end: Month | None = None
    @model_validator(mode='after')
    def dates(self):
        if (self.start is None) != (self.end is None): raise ValueError('Provide both start and end')
        if self.start and self.start > self.end: raise ValueError('Invalid period')
        return self
class Routes(PeriodInput):
    top_n: int = Field(10,ge=1,le=20)
class Connectivity(Routes):
    long_haul_threshold: float = Field(2500,gt=1000,le=15000)
class Forecast(AirportInput):
    base_year: int | None = Field(None,ge=1900,le=2100)
    horizons: list[Annotated[int, Field(ge=1,le=30)]] = Field(default_factory=lambda:[1,5,10,20],min_length=1,max_length=5)
