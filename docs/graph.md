# LangGraph workflow

Generated from `create_workflow()`; do not edit by hand.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	router(router)
	research(research)
	orchestrator(orchestrator)
	worker(worker)
	reducer(reducer)
	__end__([<p>__end__</p>]):::last
	__start__ --> router;
	orchestrator -.-> worker;
	research --> orchestrator;
	router -.-> orchestrator;
	router -.-> research;
	worker --> reducer;
	reducer --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
