from pathlib import Path
from pydantic import BaseModel, ConfigDict
from lab.core.starlark import eval_starlark_file
from lab.core.schema.spec import SpecModel
from lab.core.schema.components import ComponentProfile, ComponentsModel, SelectedPart
from lab.core.schema.scenarios import OperatingCorner, ScenariosModel
from lab.core.schema.deck import DeckModel, SlideSpec


class ProjectBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    root: Path
    spec: SpecModel
    components: ComponentsModel
    scenarios: ScenariosModel
    deck: DeckModel


def load_project(project_dir: Path) -> ProjectBundle:
    resolved = project_dir.resolve()
    spec_data = eval_starlark_file(resolved / "spec.star", resolved)
    comp_data = eval_starlark_file(resolved / "components.star", resolved)
    scen_data = eval_starlark_file(resolved / "scenarios.star", resolved)
    deck_data = eval_starlark_file(resolved / "deck.star", resolved)
    return ProjectBundle(
        name=resolved.name,
        root=resolved,
        spec=SpecModel.model_validate(spec_data["SPEC"]),
        components=ComponentsModel.model_validate(comp_data["COMPONENTS"]),
        scenarios=ScenariosModel.model_validate(scen_data["SCENARIOS"]),
        deck=DeckModel.model_validate(deck_data["DECK"]),
    )
