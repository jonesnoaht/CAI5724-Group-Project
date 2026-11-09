"""Source-level user-flow review for the Close to Home Streamlit demo.

The gate is deterministic. A vision model may advise later. It does not
decide eligibility, and it does not replace this review.
"""

from ux_review.review import review_sources, review_tree

__all__ = ["review_sources", "review_tree"]
