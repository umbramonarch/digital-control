from pydantic import BaseModel, ConfigDict, Field


class ComponentProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cable_r_ohm: float = Field(ge=0.0)
    cable_l_h: float = Field(ge=0.0)
    cin_f: float = Field(gt=0.0)
    cin_esr_ohm: float = Field(ge=0.0)
    cin_esl_h: float = Field(ge=0.0)
    l_out_h: float = Field(gt=0.0)
    l_dcr_25c_ohm: float = Field(ge=0.0)
    l_tempco_per_k: float = Field(ge=0.0)
    cout_f: float = Field(gt=0.0)
    cout_esr_25c_ohm: float = Field(ge=0.0)
    cout_esr_70c_ohm: float = Field(ge=0.0)
    cout_esl_h: float = Field(ge=0.0)
    r_shunt_ohm: float = Field(ge=0.0)
    l_shunt_h: float = Field(ge=0.0)
    rds_on_25c_ohm: float = Field(ge=0.0)
    rds_on_70c_ohm: float = Field(ge=0.0)
    diode_vf_25c_v: float = Field(ge=0.0)
    diode_vf_70c_v: float = Field(ge=0.0)
    diode_rd_25c_ohm: float = Field(ge=0.0)
    diode_rd_70c_ohm: float = Field(ge=0.0)
    gate_rise_s: float = Field(ge=0.0)


class SelectedPart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    manufacturer: str
    part_number: str
    package: str
    datasheet_url: str
    v_rated_v: float = Field(gt=0.0)
    i_cont_a: float = Field(gt=0.0)
    i_pulse_a: float = Field(gt=0.0)
    key_params_25c: dict[str, float | str]
    key_params_70c: dict[str, float | str]
    notes: str


class ComponentsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    profiles: dict[str, ComponentProfile]
    selected_bom: list[SelectedPart] = Field(default_factory=list)
