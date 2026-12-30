"""scripts/fetch_genrank_api.py 를 가짜 API 응답으로 검증한다.

실제 API는 하루 1,000회 한도가 있어 테스트에서 부르지 않는다. 문서 v2.13.1의 응답 모양
(runs / regions / categories / questions/results / categories/{key}/questions / questions/{slug}/results)을
흉내 내어, 주간 수집 → TSV → build_snapshot.parse_tsv 가 이어지는지 확인한다.
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_api(calls):
    runs = {"runs": [
        {"week_start": "2026-12-27", "scope": "regional", "status": "completed"},
        {"week_start": "2026-12-20", "scope": "regional", "status": "completed"},
        {"week_start": "2027-01-03", "scope": "regional", "status": "running"},
    ]}
    regions = {"regions": [
        {"slug": "daegu", "leaves": [
            {"key": "places-cafes", "published": True, "weeks_measured": 3},
            {"key": "services-health-dental", "published": True, "weeks_measured": 3},
            {"key": "hidden-draft", "published": False, "weeks_measured": 0},
        ]},
        {"slug": "daegu-suseong", "leaves": [
            {"key": "places-cafes", "published": True, "weeks_measured": 3},
        ]},
    ]}
    categories = {"categories": [
        {"key": "places", "name_ko": "장소 및 위치", "level": 0, "parent_key": None},
        {"key": "places-cafes", "name_ko": "카페 및 베이커리", "level": 1, "parent_key": "places"},
        {"key": "services", "name_ko": "서비스", "level": 0, "parent_key": None},
        {"key": "services-health-dental", "name_ko": "치과", "level": 1, "parent_key": "services"},
        {"key": "hidden-draft", "name_ko": "임시", "level": 1, "parent_key": "services"},
    ]}

    def cells(top_list):
        return {
            "models": [{"model_id": "m1", "weight": 1.0}, {"model_id": "m2", "weight": 0.5}],
            "cells_4w": {
                "cells": top_list,
                "entities": [{"id": "e1", "slug": "cafe-a-daegu", "name": "카페 A"},
                             {"id": "e2", "slug": "cafe-b-daegu", "name": "카페 B"},
                             {"id": "e3", "slug": "dental-a-daegu", "name": "치과 A"}],
            },
            "responses": [],
        }

    def get(path, **params):
        calls.append((path, params))
        if path == "/runs":
            return runs
        if path == "/regions":
            return regions
        if path == "/categories":
            return categories
        if path == "/questions/results":
            slugs = params["slugs"].split(",")
            out = []
            for s in slugs:
                if s == "places-cafes--daegu":
                    res = cells([
                        {"entity_id": "e1", "model_id": "m1", "trials": 10, "mentions": 8, "mean_rank": 1.5},
                        {"entity_id": "e1", "model_id": "m2", "trials": 10, "mentions": 8, "mean_rank": 1.5},
                        {"entity_id": "e2", "model_id": "m1", "trials": 10, "mentions": 3, "mean_rank": 2.5},
                    ])
                    res["question"] = {"slug": s}
                    out.append(res)
                elif s == "places-cafes--daegu-suseong":
                    res = cells([
                        {"entity_id": "e1", "model_id": "m1", "trials": 10, "mentions": 9, "mean_rank": 1.0},
                        {"entity_id": "e2", "model_id": "m1", "trials": 10, "mentions": 5, "mean_rank": 2.0},
                    ])
                    res["question"] = {"slug": s}
                    out.append(res)
            return {"results": out, "missing": ["services-health-dental--daegu"]}
        if path == "/categories/services-health-dental/questions":
            assert params.get("region_id") == "daegu"
            return {"questions": [{"slug": "dental-alt-slug", "status": "active"}]}
        if path == "/questions/dental-alt-slug/results":
            res = cells([
                {"entity_id": "e3", "model_id": "m1", "trials": 10, "mentions": 9, "mean_rank": 1.2},
                {"entity_id": "e2", "model_id": "m1", "trials": 10, "mentions": 2, "mean_rank": 2.0},
            ])
            res["question"] = {"slug": "dental-alt-slug"}
            return res
        raise AssertionError(f"unexpected API call {path} {params}")

    return get


def test_week_label():
    F = load_module("fetch_genrank_api", os.path.join(ROOT, "scripts", "fetch_genrank_api.py"))
    assert F.week_label("2026-12-27") == ("2026-53", "2026-53 주")
    assert F.week_label("2026-12-20") == ("2026-52", "2026-52 주")
    assert F.week_label("2027-01-03") == ("2027-01", "2027-01 주")


def test_collect_from_api_shapes_and_parse_tsv(tmp_path, monkeypatch):
    F = load_module("fetch_genrank_api_t", os.path.join(ROOT, "scripts", "fetch_genrank_api.py"))
    B = load_module("build_snapshot_t", os.path.join(ROOT, "scripts", "build_snapshot.py"))
    calls = []
    monkeypatch.setattr(F, "get", fake_api(calls))
    monkeypatch.setattr(F, "RAW", str(tmp_path))
    monkeypatch.setattr(F, "MIN_INTERVAL", 0)
    monkeypatch.setattr(F, "API", "https://example.invalid/api/v2")

    meta = F.collect()
    assert meta["week_start"] == "2026-12-27"
    assert meta["week"] == "2026-53 주"
    assert meta["source"] == "api"
    daegu = os.path.join(tmp_path, "genrank_daegu_2026-53.tsv")
    sus = os.path.join(tmp_path, "genrank_daegu-suseong_2026-53.tsv")
    assert os.path.exists(daegu) and os.path.exists(sus)
    assert os.path.exists(os.path.join(tmp_path, "last_fetch.json"))

    # build_snapshot.parse_tsv 가 그대로 읽을 수 있는 형식인지
    m, cats = B.parse_tsv(daegu)
    assert m["URL"] == "https://www.genrank.com/ko-kr/r/daegu"
    names = [c["name"] for c in cats]
    assert names == ["카페 및 베이커리", "치과"]  # 발행 안 된 hidden-draft 는 빠진다
    cafe = cats[0]
    assert cafe["group"] == "장소 및 위치"  # parent_key 를 거슬러 최상위 그룹 이름
    assert cafe["href"] == "/ko-kr/c/places-cafes/r/daegu"
    assert cafe["items"][0]["rank"] == 1 and cafe["items"][0]["name"] == "카페 A"
    assert cafe["items"][0]["href"] == "/ko-kr/e/cafe-a-daegu"
    assert cafe["items"][0]["score"] > cafe["items"][1]["score"] > 0
    dental = cats[1]
    assert dental["items"][0]["name"] == "치과 A"  # slug 규칙에 없어 질문 목록으로 보완한 업종

    ms, cs = B.parse_tsv(sus)
    assert cs[0]["name"] == "카페 및 베이커리" and cs[0]["items"][0]["name"] == "카페 A"

    # 호출 예산: 89+35 업종을 묶음 호출로 읽으려는 설계(테스트에서는 3개 질문만)
    bulk = [c for c in calls if c[0] == "/questions/results"]
    assert len(bulk) == 1
