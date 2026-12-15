from copy import deepcopy

import pytest

from scripts import development_offline_route_d15_prepare_v1 as prepare
from o2o_dps.offline_route_d15_search_v1 import FULL_SOURCE_IDS
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from test_offline_route_d15_search_v1 import _panel


def test_existing_partitions_use_observed_fury_sources_not_smallest_file(tmp_path):
    anchor = tmp_path / "anchor.z.jsonl.gz"
    anchor.write_bytes(b"anchor" * 6)
    (tmp_path / "anchor.a.jsonl.gz").write_bytes(b"a")
    (tmp_path / "unknown-spec.a.jsonl.gz").write_bytes(b"tiny")
    for name in prepare.PROVEN_DONOR_PARTITIONS:
        (tmp_path / name).write_bytes(b"observed-fury")
    chosen = prepare.select_stage5_partitions_v1(anchor)
    assert tuple(path.name for path in chosen) == ("anchor.z.jsonl.gz", *prepare.PROVEN_DONOR_PARTITIONS)


def test_smoke_selects_real_panel_members_without_scores_or_mutating_panel():
    panel = _panel()
    before = deepcopy(panel)
    probes = prepare.route_smoke_manifests_v1(panel)
    assert panel == before
    assert tuple(row["candidate_id"] for row in probes[:3]) == FULL_SOURCE_IDS
    assert len(probes) == len({row["candidate_id"] for row in probes})
    assert all(row in panel["manifests"] for row in probes)
    assert any(isinstance(route_wave_program_from_dict_v1(row["program"]),
                          FragmentWaveProgramV1) for row in probes)
    assert any(isinstance(route_wave_program_from_dict_v1(row["program"]),
                          SourceFragmentWaveProgramV1) for row in probes)
    selected = {row["candidate_id"] for row in probes}
    for family in ("replace_two", "wait_or_fallback"):
        for kind in ("INDEPENDENT_OFFLINE_FRAGMENT_PROGRAM", "FULL_SOURCE_COMPOSITION"):
            operations = [row for row in panel["coverage"]["candidate_operations"]
                          if row["operation_family"] == family and row["program_kind"] == kind]
            assert all(row["candidate_id"] in selected for row in operations[:2])


def test_incomplete_smoke_is_rejected_instead_of_silently_running_only_baselines():
    panel = _panel()
    panel["coverage"]["candidate_operations"] = []
    with pytest.raises(ValueError, match="both independent/joint branches"):
        prepare.route_smoke_manifests_v1(panel)


@pytest.mark.parametrize("activations", [[], [{"fragment_index": 0}]])
def test_source_child_calls_or_activation_without_fragment_execution_is_not_a_pass(activations):
    with pytest.raises(RuntimeError, match="native replacement GCD"):
        prepare.adjudicate_route_smoke_v1([{
            "program_kind": "SourceFragmentWaveProgramV1", "block_activations": activations,
            "source_child_audit_count": 100,
            "accepted_gcd_actions": [{"owner_kind": "SOURCE_GCD"}]}])
