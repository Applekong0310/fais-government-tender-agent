"""Sanity check that the Python environment and package layout are working."""

import yaml

import fais_agent


def test_fais_agent_package_importable():
    assert fais_agent.__version__ == "0.1.0"


def test_pyyaml_available():
    data = yaml.safe_load("key: value")
    assert data == {"key": "value"}
