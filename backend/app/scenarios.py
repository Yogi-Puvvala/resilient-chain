import json
from pathlib import Path
from enum import StrEnum
from pydantic import BaseModel, NonNegativeInt, ConfigDict

class Role(StrEnum):
    SUPPLIER = "SUPPLIER"
    MANUFACTURER = "MANUFACTURER"
    LOGISTICS = "LOGISTICS"
    RETAILER = "RETAILER"

DATA = Path(__file__).resolve().parents[2] / "fixtures/scenarios.json"


class Summary(BaseModel):
    scenario_id: str
    name: str
    description: str


class Agent(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)
    __pydantic_extra__: dict[str, NonNegativeInt]
    agent_id: str
    role: Role
    name: str


class Scenario(BaseModel):
    scenario_id: str
    name: str
    seed: int
    agents: dict[str, Agent]
    allowed_links: dict[str, list[tuple[str, str]]]
    utility_weights: dict[Role, tuple[float, float, float, float]]
    config: dict
    demo_shock: list[dict]


def catalog():
    return json.loads(DATA.read_text(encoding="utf8"))


def load(scenario_id="normal"):
    data = catalog()
    item = next((s for s in data["scenarios"] if s["scenario_id"] == scenario_id), None)
    if item is None:
        raise ValueError("Unknown scenario")
    agents = {a["agent_id"]: a for a in data["base_agents"]}
    for key, changes in item["private_overrides"].items():
        agents[key].update(changes)
    for change in item["initial_changes"]:
        agent = agents[change["agent_id"]]
        fields = {
            "STOCK_CHANGE": {"SUPPLIER":"stock_units"},
            "DEMAND_CHANGE": {"RETAILER":"demand_units"},
            "CAPACITY_CHANGE": {"MANUFACTURER":"production_capacity_units", "LOGISTICS":"transport_capacity_units"},
            "DELIVERY_DELAY": {"MANUFACTURER":"production_days", "SUPPLIER":"lead_time_days", "LOGISTICS":"transit_days"},
            "COST_CHANGE": {"MANUFACTURER":"unit_conversion_cost_paise", "SUPPLIER":"unit_cost_paise", "LOGISTICS":"unit_cost_paise"},
        }
        agent[fields[change["type"]][agent["role"]]] = change["new_value"]
    return Scenario(**(data | item | {"agents":agents}))
