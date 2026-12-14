"""Create LangGraph checkpoint tables without running a generation job."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.graph.checkpoint import aclose_checkpointer, get_checkpointer


async def main() -> None:
    checkpointer = await get_checkpointer()
    print(f"Checkpointer ready: {type(checkpointer).__name__}")
    await aclose_checkpointer()


if __name__ == "__main__":
    asyncio.run(main())
