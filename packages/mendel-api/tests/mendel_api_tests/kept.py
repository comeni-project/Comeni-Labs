"""A real kept pipeline in a temporary folder, with no database."""

import pytest
from comeni_core.plan.draft import DraftGraph
from mendel_api.services import bundle, drafts

STAR = "nf-core/star/align@2.7.11b"
SORT = "nf-core/samtools/sort@1.24"
COUNTS = "nf-core/subread/featurecounts@2.1.1"
GENOME = "nf-core/star/genomegenerate@2.7.11b"

SPINE = (
    [("index", GENOME), ("align", STAR), ("sort", SORT), ("counts", COUNTS)],
    [
        ("index", "index", "align", "index"),
        ("align", "bam", "sort", "bam"),
        ("sort", "bam", "counts", "bam"),
    ],
)


def _graph(nodes, edges=()):
    return DraftGraph.model_validate(
        {
            "nodes": [{"id": i, "contract_id": c} for i, c in nodes],
            "edges": [
                {"from_node": a, "from_port": b, "to_node": c, "to_port": d} for a, b, c, d in edges
            ],
        }
    )


@pytest.fixture
def kept(monkeypatch, tmp_path):
    """A real kept pipeline under `tmp_path/a-draft`, with both services pointed at it."""
    monkeypatch.setattr(drafts, "_load", lambda draft_id: drafts.Stored(_graph(*SPINE), None, None))
    monkeypatch.setattr(drafts, "_output_root", lambda: tmp_path)
    monkeypatch.setattr(bundle, "_directory", lambda draft_id: tmp_path / draft_id)
    monkeypatch.setattr(drafts, "_record_kept", lambda *recorded: None)
    drafts.keep("a-draft")
    return "a-draft"
