from langgraph.graph import END, START, StateGraph

from ..container import Container
from ..nodes.orchestrator import OrchestratorNode, fanout
from ..nodes.reducer import ImageWorkerNode, ReducerNode
from ..nodes.researcher import ResearcherNode
from ..nodes.router import RouterNode, route_next
from ..nodes.worker import WorkerNode
from ..schemas.models import State


def create_workflow(container: Container):
    # Initialize nodes with ports from the composition root.
    router = RouterNode(container.llm)
    researcher = ResearcherNode(container.llm, container.search)
    orchestrator = OrchestratorNode(container.llm)
    worker = WorkerNode(container.llm)
    reducer = ReducerNode(container.llm, container.ids)
    image_worker = ImageWorkerNode(container.image_generator)

    # --- Reducer Subgraph (Optimized with Fanout) ---
    reducer_graph = StateGraph(State)
    reducer_graph.add_node("merge_content", reducer.merge_content)
    reducer_graph.add_node("decide_images", reducer.decide_images)
    reducer_graph.add_node("image_worker", image_worker)
    reducer_graph.add_node("finalize_blog", reducer.finalize_blog)

    reducer_graph.add_edge(START, "merge_content")
    reducer_graph.add_edge("merge_content", "decide_images")
    
    # Fanout Images: decide_images -> image_worker (multiple) -> finalize_blog
    reducer_graph.add_conditional_edges(
        "decide_images", 
        reducer.fanout_images, 
        ["image_worker", "finalize_blog"]
    )
    reducer_graph.add_edge("image_worker", "finalize_blog")
    reducer_graph.add_edge("finalize_blog", END)
    
    reducer_subgraph = reducer_graph.compile()

    # --- Main Graph ---
    graph = StateGraph(State)
    graph.add_node("router", router)
    graph.add_node("research", researcher)
    graph.add_node("orchestrator", orchestrator)
    graph.add_node("worker", worker)
    graph.add_node("reducer", reducer_subgraph)

    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", route_next, {"research": "research", "orchestrator": "orchestrator"})
    graph.add_edge("research", "orchestrator")

    graph.add_conditional_edges("orchestrator", fanout, ["worker"])
    graph.add_edge("worker", "reducer")
    graph.add_edge("reducer", END)

    return graph.compile()
