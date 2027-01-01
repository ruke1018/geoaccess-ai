# 자율 연구 디렉터

실제 연구 앱은 [Director Lab](../director_lab/README.md)에서 실행합니다. [첫 실험과 보고서](../director_lab/results/)에서 모델 선택 기준, 오류 수정, 지역별 오차, 3C4P를 확인할 수 있습니다. 정기 실행은 [운영 지침](../director_lab/OPERATIONS.md)을 사용합니다.

저장소 루트의 agent_orchestrator.py는 기존 체크 전용 도구입니다. 아래는 그 도구의 초기 범위를 설명합니다.

# AI project development agent — MVP 1

## Current implementation
This is a **deterministic orchestration skeleton**, not yet an autonomous LLM coding agent.
It converts a goal into a structured plan, runs allowlisted tests and syntax checks, and writes an evidence report.
It does not yet generate code, fix failures, push commits, or deploy automatically.

## Run
```bash
pip install -r requirements.txt
python agent_orchestrator.py --goal "Improve GeoAccess spatial accessibility analysis" --report agent_report.json
```

