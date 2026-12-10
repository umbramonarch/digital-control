from pydantic import BaseModel, ConfigDict


class SpecSheetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpecRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group: str
    parameter: str
    value: str
    notes: str


class StateNode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    name: str
    group: str
    pwm_enabled: bool
    control_mode: str
    iref_a: float
    duration_s: float


class StateEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_state: str
    to_state: str
    event: str


class SpecSheetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    title: str
    concept_summary: list[str]
    prompt_to_result: list[dict[str, str]]
    spec_rows: list[SpecRow]
    mermaid_chart: str
    states: list[StateNode]
    edges: list[StateEdge]
