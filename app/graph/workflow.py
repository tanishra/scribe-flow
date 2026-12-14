from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

from ..domain.budgets import BudgetExceeded
from ..domain.jobs import JobCancelled
from ..nodes.editor import EditorNode
from ..nodes.orchestrator import OrchestratorNode
from ..nodes.outline import OutlineApproval
from ..nodes.reducer import ImageWorkerNode, ReducerNode
from ..nodes.researcher import ResearcherNode
from ..nodes.router import RouterNode, route_next
from ..nodes.worker import WorkerNode
from ..nodes.writer import WriteSections
from ..schemas.models import State


def create_workflow(container, checkpointer=None):
    settings = container.settings
    retry_policy = RetryPolicy(
        max_attempts=settings.graph_node_retry_attempts,
        initial_interval=settings.graph_node_retry_initial_seconds,
        backoff_factor=2.0,
        max_interval=settings.graph_node_retry_max_seconds,
        jitter=True,
        retry_on=lambda exc: not isinstance(
            exc,
            (BudgetExceeded, JobCancelled),
        ),
    )
    timeout = settings.graph_node_timeout_seconds

    # Initialize nodes with ports from the composition root.
    router = RouterNode(container.llm)
    researcher = ResearcherNode(
        container.llm,
        container.search,
        settings=settings,
    )
    orchestrator = OrchestratorNode(container.llm)
    outline = OutlineApproval()
    worker = WorkerNode(container.llm)
    writer = WriteSections(worker, settings=settings)
    editor = EditorNode(
        container.llm,
        settings=settings,
        url_checker=container.url_checker,
    )
    reducer = ReducerNode(container.llm, container.ids, settings=settings)
    image_worker = ImageWorkerNode(
        container.image_generator,
        settings=settings,
    )

    # --- Reducer Subgraph (Optimized with Fanout) ---
    reducer_graph = StateGraph(State)
    reducer_graph.add_node(
        "merge_content",
        reducer.merge_content,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    if settings.enable_editor_pass:
        reducer_graph.add_node(
            "editor",
            editor,
            retry_policy=retry_policy,
            timeout=timeout,
        )
    reducer_graph.add_node(
        "decide_images",
        reducer.decide_images,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    reducer_graph.add_node(
        "image_worker",
        image_worker,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    reducer_graph.add_node(
        "finalize_blog",
        reducer.finalize_blog,
        retry_policy=retry_policy,
        timeout=timeout,
    )

    reducer_graph.add_edge(START, "merge_content")
    if settings.enable_editor_pass:
        reducer_graph.add_edge("merge_content", "editor")
        reducer_graph.add_edge("editor", "decide_images")
    else:
        reducer_graph.add_edge("merge_content", "decide_images")
    reducer_graph.add_conditional_edges(
        "decide_images",
        reducer.fanout_images,
        ["image_worker", "finalize_blog"],
    )
    reducer_graph.add_edge("image_worker", "finalize_blog")
    reducer_graph.add_edge("finalize_blog", END)

    reducer_subgraph = reducer_graph.compile()

    # --- Main Graph ---
    graph = StateGraph(State)
    graph.add_node(
        "router",
        router,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    graph.add_node(
        "research",
        researcher,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    graph.add_node(
        "orchestrator",
        orchestrator,
        retry_policy=retry_policy,
        timeout=timeout,
    )
    graph.add_node(
        "writer",
        writer,
        retry_policy=retry_policy,
        timeout=settings.graph_writer_timeout_seconds,
    )
    graph.add_node(
        "reducer",
        reducer_subgraph,
        retry_policy=retry_policy,
        timeout=timeout * 2,
    )

    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router",
        route_next,
        {"research": "research", "orchestrator": "orchestrator"},
    )
    graph.add_edge("research", "orchestrator")

    if settings.enable_outline_approval:
        graph.add_node(
            "outline_approval",
            outline,
            retry_policy=retry_policy,
            timeout=timeout,
        )
        graph.add_edge("orchestrator", "outline_approval")
        graph.add_edge("outline_approval", "writer")
    else:
        graph.add_edge("orchestrator", "writer")

    graph.add_edge("writer", "reducer")
    graph.add_edge("reducer", END)

    return graph.compile(checkpointer=checkpointer)
