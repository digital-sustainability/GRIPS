"""
Generator strategy interface.

Defines the ABC that all generator implementations must satisfy, a
``GeneratorInput`` envelope that carries every possible input (each
implementation picks what it needs), and a factory function to resolve
a strategy name to a concrete class.
"""

from __future__ import annotations

import asyncio
import contextvars
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shared.schemas import RagChunk, VerificationResult, WebSearchRawResponse


class GeneratorStrategy(str, Enum):
    STANDARD = "standard"
    EXPERIMENTAL = "experimental"
    TOT_BFS = "tot_bfs"
    TOT_BFS_REVERSE = "tot_bfs_reverse"
    TOT_BFS_BUNDLED = "tot_bfs_bundled"
    TOT_DFS = "tot_dfs"
    COT_TOPDOWN = "cot_topdown"
    COT_BOTTOMUP = "cot_bottomup"


EXPERIMENTAL_FAMILY: frozenset[GeneratorStrategy] = frozenset({
    GeneratorStrategy.EXPERIMENTAL,
    GeneratorStrategy.TOT_BFS,
    GeneratorStrategy.TOT_BFS_REVERSE,
    GeneratorStrategy.TOT_BFS_BUNDLED,
    GeneratorStrategy.TOT_DFS,
    GeneratorStrategy.COT_TOPDOWN,
    GeneratorStrategy.COT_BOTTOMUP,
})


@dataclass
class GeneratorInput:
    """Union envelope of all inputs any generator implementation may need."""

    prompt: str
    sector: str | None = None
    run_dir: Path | None = None

    # Standard path (post-verification)
    verified: list[VerificationResult] | None = None

    # Experimental path (pre-verification, raw chunks)
    chunks: list[RagChunk] | None = None
    web_raw: WebSearchRawResponse | None = None


class BaseGenerator(ABC):
    """Abstract base class for criteria generation strategies."""

    @abstractmethod
    def generate(self, inp: GeneratorInput) -> str:
        """Return a JSON string of generated criteria rows.

        Implementations must validate that the fields they need are
        present on *inp* and raise ``ValueError`` otherwise.
        """

    async def async_generate(self, inp: GeneratorInput) -> str:
        """Async variant of generate().

        Default implementation runs the sync generate() in a thread-pool
        executor so the event loop stays free and ContextVar propagation
        works correctly for SSE streaming.

        Override this in subclasses that are natively async (e.g. TotBfsGenerator)
        to call their coroutine directly, keeping SSE events on the same event loop
        where set_sse_queue() was called.
        """
        loop = asyncio.get_running_loop()
        ctx = contextvars.copy_context()
        return await loop.run_in_executor(None, lambda: ctx.run(self.generate, inp))


def get_generator(strategy: str | GeneratorStrategy) -> BaseGenerator:
    """Resolve a strategy to a concrete generator instance.

    Uses lazy imports to avoid circular dependencies.
    Accepts both ``GeneratorStrategy`` enum members and their plain string values.
    """
    try:
        s = GeneratorStrategy(strategy)
    except ValueError:
        raise ValueError(
            f"Unknown generator strategy: {strategy!r}. "
            f"Valid options: {[e.value for e in GeneratorStrategy]}"
        )
    match s:
        case GeneratorStrategy.STANDARD:
            from coordinator.generation.generator import StandardGenerator
            return StandardGenerator()
        case GeneratorStrategy.EXPERIMENTAL:
            from coordinator.generation.generator_experimental import ExperimentalGenerator
            return ExperimentalGenerator()
        case GeneratorStrategy.TOT_BFS:
            from coordinator.generation.generator_tot_bfs import TotBeamDependentContextBfsGenerator
            return TotBeamDependentContextBfsGenerator()
        case GeneratorStrategy.TOT_BFS_REVERSE:
            from coordinator.generation.generator_tot_reverse import ReverseTotBfsGenerator
            return ReverseTotBfsGenerator()
        case GeneratorStrategy.TOT_BFS_BUNDLED:
            from coordinator.generation.generator_tot_bfs_bundled_generation import TotBfsBundledGenerator
            return TotBfsBundledGenerator()
        case GeneratorStrategy.TOT_DFS:
            from coordinator.generation.generator_tot_dfs import TotDfsGenerator
            return TotDfsGenerator()
        case GeneratorStrategy.COT_TOPDOWN:
            from coordinator.generation.generator_cot_topdown import CotTopDownGenerator
            return CotTopDownGenerator()
        case GeneratorStrategy.COT_BOTTOMUP:
            from coordinator.generation.generator_cot_bottomup import CotBottomUpGenerator
            return CotBottomUpGenerator()
