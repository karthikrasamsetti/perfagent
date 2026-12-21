"""F3: region settings are checked strictly and split the load by weight and machines."""

from __future__ import annotations

from fractions import Fraction

import pytest
from pydantic import ValidationError

from perfagent.gitexport.regions import LoadRegion, parse_regions, region_parts, region_warnings, require_runners
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

EU = {
    "name": "eu-west",
    "github_runs_on": ["self-hosted", "eu-west"],
    "azure_pool": "perf-eu-west",
    "weight": 2,
    "machines": 2,
}
US = {"name": "us-east", "github_runs_on": ["self-hosted", "us-east"], "azure_pool": "perf-us-east"}


def test_weights_and_machines_give_exact_segments():
    parts, sequence = region_parts(parse_regions([EU, US]))
    assert parts == [
        {"part": 1, "region": "eu-west", "segment": "0:1/3"},
        {"part": 2, "region": "eu-west", "segment": "1/3:2/3"},
        {"part": 3, "region": "us-east", "segment": "2/3:1"},
    ]
    assert sequence == "0,1/3,2/3,1"


def test_segments_always_cover_the_whole_load_once():
    regions = parse_regions(
        [{"name": f"r{i}", "weight": w, "machines": m} for i, (w, m) in enumerate([(3, 4), (7, 3), (1, 5), (10, 2)])]
    )
    parts, sequence = region_parts(regions)
    assert len(parts) == 14
    bounds = [Fraction(value) for value in sequence.split(",")]
    assert bounds[0] == 0 and bounds[-1] == 1 and bounds == sorted(set(bounds))
    for part, (start, end) in zip(parts, zip(bounds, bounds[1:], strict=False), strict=True):
        assert [Fraction(v) for v in part["segment"].split(":")] == [start, end]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "EU"},
        {"name": "eu_west"},
        {"name": "all"},
        {"name": "a" * 25},
        {"name": "eu: west"},
        {"name": "eu", "github_runs_on": ["${{ secrets.X }}"]},
        {"name": "eu", "github_runs_on": ["$(whoami)"]},
        {"name": "eu", "github_runs_on": ["a: b"]},
        {"name": "eu", "github_runs_on": ["x\nrun: evil"]},
        {"name": "eu", "github_runs_on": ['"quoted"']},
        {"name": "eu", "github_runs_on": ["a", "a"]},
        {"name": "eu", "github_runs_on": ["a", "b", "c", "d"]},
        {"name": "eu", "azure_pool": "Microsoft-hosted"},
        {"name": "eu", "azure_pool": "pool#1"},
        {"name": "eu", "azure_pool": " leading"},
        {"name": "eu", "weight": 0},
        {"name": "eu", "weight": 11},
        {"name": "eu", "machines": 11},
        {"name": "eu", "extra": 1},
    ],
)
def test_unsafe_or_out_of_range_values_are_refused(bad):
    with pytest.raises(ValidationError):
        parse_regions([bad])


def test_set_limits():
    with pytest.raises(ValidationError):
        parse_regions([{"name": f"r{i}"} for i in range(6)])
    with pytest.raises(ValidationError):
        parse_regions([{"name": "eu"}, {"name": "eu"}])
    with pytest.raises(ValidationError, match="20 machines"):
        parse_regions([{"name": "a", "machines": 10}, {"name": "b", "machines": 10}, {"name": "c"}])
    assert len(parse_regions([{"name": "a", "machines": 10}, {"name": "b", "machines": 10}])) == 2
    assert parse_regions(None) == []


def test_pool_names_may_have_spaces_and_job_ids_never_collide():
    regions = parse_regions([{"name": "eu-west", "azure_pool": "Perf EU West"}, {"name": "euwest", "azure_pool": "x"}])
    assert [r.job_id for r in regions] == ["performance_eu_west", "performance_euwest"]


def test_each_exported_ci_needs_its_runner():
    regions = parse_regions([{"name": "eu", "github_runs_on": ["eu"]}])
    require_runners(regions, ["github", "jenkins"])
    with pytest.raises(ValueError, match="Azure agent pool"):
        require_runners(regions, ["azure"])


def test_warnings_do_not_block():
    regions = [
        LoadRegion(name="eu", github_runs_on=["ubuntu-latest"], azure_pool="p"),
        LoadRegion(name="us", github_runs_on=["ubuntu-latest"], azure_pool="p", machines=3),
    ]
    warnings = region_warnings(regions, ["github", "azure", "gitlab"], peak_users=2)
    assert any("Jenkins and GitLab" in w for w in warnings)
    assert any("GitHub-hosted label" in w for w in warnings)
    assert any("same GitHub runner labels" in w for w in warnings)
    assert any("same Azure agent pool" in w for w in warnings)
    assert any("gets no users" in w for w in warnings)
    assert region_warnings([], ["gitlab"]) == []


def test_projects_save_checked_regions_and_omit_the_key_when_empty(setup):
    client, _, _, _, _ = setup
    body = {"name": "Regions", "target_url": "http://fixture.test", "ci": ["github", "azure"]}
    plain = client.post("/api/projects", json=body).json()
    assert "load_regions" not in plain
    saved = client.put(f"/api/projects/{plain['project_id']}", json={**body, "load_regions": [EU, US]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["load_regions"][1] == {**US, "weight": 1, "machines": 1}
    missing_pool = client.put(
        f"/api/projects/{plain['project_id']}",
        json={**body, "load_regions": [{"name": "eu", "github_runs_on": ["eu"]}]},
    )
    assert missing_pool.status_code == 422 and "Azure agent pool" in missing_pool.text
    unsafe = client.put(
        f"/api/projects/{plain['project_id']}",
        json={**body, "load_regions": [{**EU, "github_runs_on": ["${{ github.token }}"]}]},
    )
    assert unsafe.status_code == 422
    cleared = client.put(f"/api/projects/{plain['project_id']}", json=body).json()
    assert "load_regions" not in cleared
