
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

    # Generation task inputs are local to a Send payload.
    generation_worker_name: str
    generation_context: dict[str, Any]

    # Workers write only their own key. None clears a previous error.
    generation_results: Annotated[dict[str, Any], merge_dicts]
    generation_errors: Annotated[dict[str, str | None], merge_dicts]
    generation_attempts: Annotated[dict[str, int], merge_dicts]

    # Only the coordinator writes these fields.
    pending_generation_workers: list[str]
    failed_generation_workers: list[str]
    generation_input_hashes: dict[str, str]
    generation_error: str | None
    generation_missing_information: list[str]
    generation_placeholders: list[str]
    generation_validated: bool
    generated_website: dict[str, Any]
    qa_report: dict[str, Any]

    global_design_system: dict[str, Any]
    design_plan_key: str
    page_id: str
    page_spec: dict[str, Any]
    page_tasks: Annotated[dict[str, dict[str, Any]], merge_dicts]
    page_usage: Annotated[dict[str, dict[str, Any]], merge_dicts]
    failed_page_tasks: list[str]
    pending_page_tasks: list[str]
    style_overrides: dict[str, dict[str, str]]
    photo_alt: dict[str,str]
    photo_subjects: set[str]
