"""Safe public health audit of the KIPRIS Actions pipeline.

Generated even when API collection or tests fail. Never include credentials,
raw URLs with query ServiceKey, private environment values, or stack traces.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST=timezone(timedelta(hours=9))
STEPS=("checks","source","deep","story","quality","claims","desk","cross","triage")
ARTIFACTS={
    "source":"digests/patent_hunt_latest.json",
    "deep":"digests/patent_deep_latest.json",
    "story":"digests/patent_story_latest.json",
    "quality":"digests/patent_quality_latest.json",
    "claims":"digests/patent_claim_review_latest.json",
    "desk":"digests/patent_desk_latest.json",
    "cross":"digests/patent_cross_evidence_latest.json",
    "triage":"digests/patent_reporting_triage_latest.json",
}
JOINT="digests/patent_joint_verification_latest.json"


def joint_check(root,source,deep):
    """공동출원 검증 결과가 이번 실행의 공보·과거 제목 회차에서 나왔는지(12-17).

    워크플로가 이 단계 결과를 넘기지 않아, 12-10부터 일주일 동안 매 실행 실패(청구항 회차 불일치)한 것이 진단에 안 보였다.
    결과 파일의 원천 회차로 판단한다 — 같으면 이번 실행에서 만든 것, 다르면 앞 실행 결과가 남은 것."""
    entry={"path":JOINT,"exists":False,"generatedAt":None,"consistent":False}
    try:
        raw=json.loads((root/JOINT).read_text(encoding="utf-8"))
    except (OSError,ValueError,TypeError):
        return entry
    if not isinstance(raw,dict) or not isinstance(raw.get("generatedAt"),str):
        return entry
    entry.update(exists=True,generatedAt=raw["generatedAt"],
                 officialSourceGeneratedAt=raw.get("officialSourceGeneratedAt"),
                 consistent=bool(source and deep and raw.get("officialSourceGeneratedAt")==source
                                 and raw.get("deepSourceGeneratedAt")==deep))
    if "claimSourceCurrent" in raw:
        # 청구항 비교가 앞 회차(KIPRIS 공용 장부 몫 부족 등)면 그 회차 — 그 뒤 새 공보는 청구항 미검증
        entry["claimSourceCurrent"]=raw.get("claimSourceCurrent") is True
        entry["claimSnapshotAt"]=raw.get("claimSourceDatasetGeneratedAt")
    return entry


def audit(outcomes,root=Path("."),now=None):
    now=now or datetime.now(KST)
    statuses={name:(outcomes.get(name) if outcomes.get(name) in
                     ("success","failure","skipped","cancelled") else "unknown")
              for name in STEPS}
    data={}
    for step,path in ARTIFACTS.items():
        entry={"path":path,"exists":False,"generatedAt":None,"consistent":False}
        try:
            raw=json.loads((root/path).read_text(encoding="utf-8"))
            if isinstance(raw,dict) and isinstance(raw.get("generatedAt"),str):
                entry["exists"]=True
                entry["generatedAt"]=raw["generatedAt"]
                if step=="source":
                    entry["complete"]=raw.get("sourceWindowComplete") is True
                    entry["validCompanies"]=raw.get("completelyCheckedCompanies")
                    entry["checkedCompanies"]=raw.get("applicantCount")
                    entry["missingCompanies"]=[x.get("company") for x in raw.get("companyChecks",[])
                                               if x.get("status")!="checked"][:30]
                if step=="story":
                    entry["leads"]=raw.get("possibleResearchLeads")
                    entry["coverageQueries"]=raw.get("mediaQueriesCompleted")
                data[step]=entry
            else:
                data[step]=entry
        except (OSError,ValueError,TypeError):
            data[step]=entry
    # Only outputs produced by the SAME successful run count as consistent.
    source=data["source"]["generatedAt"]
    deep=data["deep"]["generatedAt"]
    if statuses["source"]=="success" and data["source"]["complete"]:
        data["source"]["consistent"]=True
    if statuses["deep"]=="success" and source:
        try:
            d=json.loads((root/ARTIFACTS["deep"]).read_text(encoding="utf-8"))
            data["deep"]["consistent"]=d.get("patentDatasetGeneratedAt")==source
        except (OSError,ValueError):
            pass
    if statuses["story"]=="success" and source and deep:
        try:
            s=json.loads((root/ARTIFACTS["story"]).read_text(encoding="utf-8"))
            data["story"]["consistent"]=(s.get("officialSourceGeneratedAt")==source and
                                         s.get("deepSourceGeneratedAt")==deep)
        except (OSError,ValueError):
            pass
    if statuses["quality"]=="success" and source and data["story"]["generatedAt"]:
        try:
            q=json.loads((root/ARTIFACTS["quality"]).read_text(encoding="utf-8"))
            data["quality"]["consistent"]=(
                q.get("officialSourceGeneratedAt")==source and
                q.get("storySourceGeneratedAt")==data["story"]["generatedAt"])
            data["quality"]["humanReviewedCurrentCandidates"]=q.get("humanReviewedCurrentCandidates")
        except (OSError,ValueError):
            pass
    if statuses["claims"]=="success" and source and deep:
        try:
            c=json.loads((root/ARTIFACTS["claims"]).read_text(encoding="utf-8"))
            data["claims"]["consistent"]=(c.get("patentDatasetGeneratedAt")==source and
                                          c.get("deepDatasetGeneratedAt")==deep)
        except (OSError,ValueError):
            pass
    if statuses["desk"]=="success" and source and deep and data["story"]["generatedAt"]:
        try:
            d=json.loads((root/ARTIFACTS["desk"]).read_text(encoding="utf-8"))
            data["desk"]["consistent"]=(
                d.get("officialSourceGeneratedAt")==source
                and d.get("deepSourceGeneratedAt")==deep
                and d.get("storySourceGeneratedAt")==data["story"]["generatedAt"]
                and d.get("candidateCount") is not None)
            data["desk"]["shortlistCount"]=d.get("shortlistCount")
            data["desk"]["publicationReady"]=d.get("publicationReady")
        except (OSError,ValueError):
            pass
    if statuses["cross"]=="success" and data["desk"]["generatedAt"]:
        try:
            c=json.loads((root/ARTIFACTS["cross"]).read_text(encoding="utf-8"))
            data["cross"]["consistent"]=(c.get("deskSourceGeneratedAt")==data["desk"]["generatedAt"])
            data["cross"]["technicalMatches"]=c.get("candidateWithSpecificTermOverlap")
        except (OSError,ValueError):
            pass
    if statuses["triage"]=="success" and data["desk"]["generatedAt"] and data["cross"]["generatedAt"]:
        try:
            t=json.loads((root/ARTIFACTS["triage"]).read_text(encoding="utf-8"))
            data["triage"]["consistent"]=(
                t.get("deskSourceGeneratedAt")==data["desk"]["generatedAt"]
                and t.get("crossSourceGeneratedAt")==data["cross"]["generatedAt"])
            data["triage"]["humanFinalSample"]=t.get("finalHumanSample")
        except (OSError,ValueError):
            pass
    data["joint"]=joint_check(root,source,deep)
    ready=(statuses["checks"]=="success" and
           all(data[k]["consistent"] for k in ("source","deep","story","quality","desk")))
    return {
        "generatedAt":now.isoformat(timespec="seconds"),
        "workflowRunId":os.environ.get("GITHUB_RUN_ID","")[:32],
        "workflowAttempt":os.environ.get("GITHUB_RUN_ATTEMPT","")[:6],
        "workflowEvent":os.environ.get("GITHUB_EVENT_NAME","")[:25],
        "steps":statuses,
        "datasets":data,
        "status":"ready" if ready else "degraded",
        "claimComparisonStatus":"ok" if data["claims"]["consistent"] else "partial_or_missing",
        "editorialQualityStatus":"ok" if data["quality"]["consistent"] else "partial_or_missing",
        "editorialDeskStatus":"ok" if data["desk"]["consistent"] else "partial_or_missing",
        "crossEvidenceStatus":"ok" if data["cross"]["consistent"] else "optional_partial_or_missing",
        "editorialTriageStatus":"ok" if data["triage"]["consistent"] else "optional_partial_or_missing",
        "jointVerificationStatus":"ok" if data["joint"]["consistent"] else "optional_stale_or_missing",
        "warning":("검증 완료된 같은 실행의 공식 수집·심층·기사 가설 파일" if ready else
                   "중간 오류·누락 또는 파일 갱신 미확인. 기존 데이터 유지·신규 단독 판단 금지"),
        "scoopConfirmed":False,
    }


def main():
    outcomes={x:os.environ.get("PIPELINE_"+x.upper(),"unknown") for x in STEPS}
    report=audit(outcomes)
    path=Path("digests/patent_run_health_latest.json")
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(path)
    print("KIPRIS run status",report["status"],"steps",report["steps"])


if __name__=="__main__":
    main()
