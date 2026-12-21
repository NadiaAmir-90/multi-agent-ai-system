
from typing import Any, Annotated, TypedDict


# =====================================================
# REDUCERS
# =====================================================

def merge_dicts(
    existing: dict[str, Any],
    updates: dict[str, Any],
) -> dict[str, Any]:
    """
    Merge dictionary updates from parallel workers.

    This prevents one worker from overwriting
    another worker's results in shared graph state.
    """

    return {
        **existing,
        **updates,
    }


# =====================================================
# WEBSITE BUILDER STATE
# =====================================================

class WebsiteBuilderState(TypedDict, total=False):

    # -------------------------------------------------
    # BUSINESS INFORMATION
    # -------------------------------------------------

    # Stable business ID used for result caching.
    business_id: str

    # Business information supplied by the user.
    business_information: str


    # -------------------------------------------------
    # ANALYSIS RESULTS
    # -------------------------------------------------

    niche_analysis: Any

    audience_analysis: Any

    competitor_analysis: Any

    seo_analysis: Any


    # -------------------------------------------------
    # HUMAN APPROVAL
    # -------------------------------------------------

    analysis_approved: bool

    analysis_feedback: str | None


    # -------------------------------------------------
    # EXECUTION RESULTS
    # -------------------------------------------------

    brand_guidelines: Any

    wireframe: Any


    # -------------------------------------------------
    # DYNAMIC WORKER EXECUTION
    # -------------------------------------------------

    # Name of the worker currently receiving a Send task.
    worker_name: str

    # Workers that still need execution or retry.
    pending_workers: list[str]

    # Results returned by individual workers.
    #
    # Example:
    # {
    #     "audience": {
    #         "status": "success",
    #         "data": ...
    #     },
    #     "seo": {
    #         "status": "failed",
    #         "error": "429 Rate limit"
    #     }
    # }

    worker_results: Annotated[
        dict[str, dict[str, Any]],
        merge_dicts,
    ]


    # -------------------------------------------------
    # WORKER RETRY TRACKING
    # -------------------------------------------------

    # Tracks how many retries each worker has received.
    #
    # Example:
    # {
    #     "audience": 0,
    #     "seo": 2,
    #     "competitor": 0
    # }

    worker_attempts: Annotated[
        dict[str, int],
        merge_dicts,
    ]

    # Workers that exceeded their retry limits.
    failed_workers: list[str]

    # Error message when analysis cannot be completed.
    analysis_error: str | None


    # -------------------------------------------------
    # RESULT CACHE
    # -------------------------------------------------

    # Hashes generated for Audience, SEO and Competitor.
    #
    # Used to retrieve or save the corresponding
    # agent results in PostgreSQL.

    worker_input_hashes: dict[str, str]

    # Hash passed to an individual worker through Send.
    input_hash: str

    # Brand guideline human approval
    brand_approved: bool
    brand_feedback: str | None



from typing import Any, Annotated, TypedDict


def merge_generation_results(
    existing: dict[str, Any],
    updates: dict[str, Any],
) -> dict[str, Any]:

    return {
        **existing,
        **updates,
    }


class WebsiteGenerationState(TypedDict, total=False):

    # Shared website information
    business_information: str
    brand_guidelines: Any
    wireframe: Any

    niche_analysis: Any
    audience_analysis: Any
    competitor_analysis: Any
    seo_analysis: Any

    # Worker-specific input
    generation_worker_name: str
    generation_context: dict[str, Any]

    # Parallel agent results
    generation_results: Annotated[
        dict[str, Any],
        merge_generation_results,
    ]

    generation_errors: Annotated[
        dict[str, str],
        merge_generation_results,
    ]

