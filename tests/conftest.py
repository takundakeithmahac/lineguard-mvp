import copy
import json
from pathlib import Path

import pytest

from lineguard.template import load_template
from lineguard.ingest import read_inputs, build_model
from lineguard.engine import run_audit

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"
DEMO_AS_OF = "2026-11-02"


@pytest.fixture(scope="session")
def template():
    return load_template("data_center")


@pytest.fixture(scope="session")
def sample_texts():
    return read_inputs(SAMPLE)


@pytest.fixture(scope="session")
def sample_audit(template, sample_texts):
    model = build_model(sample_texts, template, as_of=DEMO_AS_OF)
    return run_audit(model, template, seed=7)


@pytest.fixture(scope="session")
def golden():
    return json.loads((ROOT / "tests" / "golden" / "demo_sample.json").read_text())


def flat_template(template, **over):
    """A copy of the template with no randomness: zero slip, zero transit."""
    t = copy.deepcopy(template)
    t["suppliers"] = {}
    t["supplier_default"] = {"mean": 0, "sd": 0}
    t["routes"] = []
    t["route_default"] = {"mean": 0, "sd": 0}
    t.update(over)
    return t


def texts(schedule, equipment, orders):
    return {"schedule": schedule.strip() + "\n", "equipment": equipment.strip() + "\n", "orders": orders.strip() + "\n"}
