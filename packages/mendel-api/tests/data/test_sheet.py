"""A sample sheet joins as columns (#515): pure, no database."""

import pytest
from mendel_api.services.data import sheet

SAMPLES = ["S1", "S2", "S3"]


def _join(text, *, samples=SAMPLES, measured=(), columns=None):
    return sheet.join(text, samples=samples, measured=set(measured), columns=columns or {})


def test_a_csv_joins_its_columns_by_the_sample_header():
    joined = _join("sample,condition,batch\nS1,treated,1\nS2,control,1\nS3,treated,2\n")
    assert joined.columns == {
        "condition": {"S1": "treated", "S2": "control", "S3": "treated"},
        "batch": {"S1": "1", "S2": "1", "S3": "2"},
    }
    report = joined.report
    assert (report.sample_column, report.matched) == ("sample", 3)
    assert report.joined == ["condition", "batch"]
    assert not report.unmatched and not report.missing and not report.skipped


def test_a_tsv_is_read_by_its_tab_and_the_names_found_by_another_header():
    joined = _join("Condition\tSample_ID\nwt\tS1\nko\tS2\n")
    assert joined.report.sample_column == "Sample_ID"
    assert joined.columns == {"Condition": {"S1": "wt", "S2": "ko"}}
    assert joined.report.missing == ["S3"]


def test_without_a_named_header_the_first_column_holds_the_names():
    joined = _join("lib,condition\nS1,a\n")
    assert joined.report.sample_column == "lib"
    assert joined.columns == {"condition": {"S1": "a"}}


def test_names_match_ignoring_case_and_unknown_rows_are_reported():
    joined = _join("sample,condition\ns1,a\nS99,b\nX7,c\n")
    assert joined.columns == {"condition": {"S1": "a"}}
    assert joined.report.unmatched == ["S99", "X7"]


def test_a_name_matching_two_samples_by_case_alone_is_not_joined():
    joined = _join("sample,condition\ns1,a\n", samples=["S1", "s1x", "S1x"])
    assert joined.columns == {"condition": {"S1": "a"}}
    tied = _join("sample,condition\nS1X,a\nS1,b\n", samples=["S1", "s1x", "S1x"])
    assert tied.columns == {"condition": {"S1": "b"}}
    assert tied.report.ambiguous == ["S1X"]


def test_measured_repeated_and_empty_columns_are_skipped_with_a_reason():
    joined = _join("sample,read_length,condition,condition,notes\nS1,150,a,b,\n",
                   measured={"read_length"})
    assert joined.columns == {"condition": {"S1": "a"}}
    assert [(s.column, s.reason) for s in joined.report.skipped] == [
        ("read_length", "measured on this data already"),
        ("condition", "repeated: the first one is used"),
        ("notes", "no value for any matched sample"),
    ]


def test_an_existing_column_is_merged_and_a_bom_is_dropped():
    joined = _join("﻿sample,condition\nS2,b\n", columns={"condition": {"S1": "a", "S2": "x"}})
    assert joined.columns == {"condition": {"S1": "a", "S2": "b"}}
    assert joined.report.sample_column == "sample"


@pytest.mark.parametrize("text", ["", "sample\n", "#" * (sheet.LIMIT + 1)])
def test_what_is_not_a_sheet_is_refused(text):
    with pytest.raises(sheet.NotASheet):
        _join(text)


def test_a_sheet_that_matches_no_sample_is_refused_naming_its_column():
    with pytest.raises(sheet.NoneMatched, match="lib"):
        _join("lib,condition\nA,1\nB,2\n")


# ---- the route, against a throwaway database ----------------------------------------------

from mendel_api_tests.database import reachable  # noqa: E402

needs_db = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


@needs_db
def test_the_route_joins_a_sheet_in_one_rebuild(clean, client, root, monkeypatch):
    from mendel_api.agent import chat
    from mendel_api.services.data import scan as scanning
    from mendel_api_tests.data import draft, pairs, tick

    d = draft(client)
    tick(client, d, pairs(root / "reads", "Y1", "Y2"))
    scanning.scan(d, who="ana")
    rebuilds = []
    monkeypatch.setattr(chat, "rebuild_for_data", lambda draft_id, who: rebuilds.append(draft_id))
    got = client.post(f"/api/data/{d}/sheet",
                      json={"text": "sample,condition,batch\nY1,wt,1\nY2,ko,1\nZ9,ko,2\n"})
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["data"]["columns"] == {"condition": {"Y1": "wt", "Y2": "ko"},
                                       "batch": {"Y1": "1", "Y2": "1"}}
    assert body["report"]["matched"] == 2 and body["report"]["unmatched"] == ["Z9"]
    assert rebuilds == [d]


@needs_db
def test_the_route_refuses_a_sheet_that_matches_no_sample(clean, client, root):
    from mendel_api.services.data import scan as scanning
    from mendel_api_tests.data import draft, pairs, tick

    d = draft(client)
    tick(client, d, pairs(root / "reads", "Y1"))
    scanning.scan(d, who="ana")
    refused = client.post(f"/api/data/{d}/sheet", json={"text": "lib,condition\nA,1\n"})
    assert refused.status_code == 422 and "MI0229" in refused.text
    assert client.get(f"/api/data/{d}").json()["columns"] == {}
