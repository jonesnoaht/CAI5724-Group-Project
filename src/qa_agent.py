"""Ad-hoc Answers module (Question Answering).

Answers patient and provider questions about:
- selected trials,
- the patient's supplied history and records,
- comparable studies.

Guardrails:
- Patient answers never add trials the clinician did not select.
- Every answer cites the passage it relies on.
- The system says plainly when information is missing.
- Clinical decisions are routed back to the care team.

AI task: Question Answering (agentic LLM harness engineering).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class QAAnswer:
    answer: str
    source_passage: str
    source_nct_id: Optional[str]
    grounded: bool  # True if answer came from supplied text
    missing_info: bool  # True if the answer had to say "I don't know"


class QAAgent:
    """Agent loop with a small set of tools for grounded Q&A.

    Tools available:
      1. lookup_trial(nct_id) — retrieve a trial record by NCT number
      2. search_comparable(query) — find comparable studies via ClinicalTrials.gov API
      3. retrieve_history(patient_history) — search the patient's supplied records
    """

    def __init__(self, llm_provider: str = "mock"):
        self.llm_provider = llm_provider

    def answer(
        self,
        question: str,
        selected_trials: list,
        patient_history: str,
        user_role: str = "patient",  # "patient" or "clinician"
    ) -> QAAnswer:
        """Answer a question, grounded only in supplied text.

        user_role matters: patients can only ask about clinician-selected
        trials; clinicians can ask about the full matching results.

        The agent loop:
          1. Parse the question to determine what information is needed.
          2. Select the appropriate tool(s).
          3. Retrieve the relevant passage(s).
          4. Synthesize an answer citing the source passage.
          5. Apply role-based guardrails.
          6. If information is missing, say so plainly.
        """
        if self.llm_provider == "mock":
            return self._mock_answer(
                question, selected_trials, patient_history, user_role
            )

        # Real agent loop would go here (tool use: lookup NCT, search comparable,
        # retrieve patient-history passages).
        return self._mock_answer(
            question, selected_trials, patient_history, user_role
        )

    # ------------------------------------------------------------------
    # Tools (mock implementations for offline development)
    # ------------------------------------------------------------------
    def _mock_answer(
        self,
        question: str,
        selected_trials: list,
        patient_history: str,
        user_role: str,
    ) -> QAAnswer:
        q_lower = question.lower()
        missing = False
        grounded = False
        source = ""
        nct_id = None

        # 1. Try to match against selected trials
        for t in selected_trials:
            text = (t.title + " " + t.condition + " " + t.eligibility_criteria).lower()
            if t.nct_id.lower() in q_lower or any(
                w in text for w in q_lower.split() if len(w) > 4
            ):
                grounded = True
                source = f"From trial {t.nct_id} ({t.title}): {t.brief_summary[:200]}..."
                nct_id = t.nct_id
                break

        # 2. Patient-history questions
        if not grounded and patient_history:
            if any(w in q_lower for w in ["diagnosis", "cancer", "stage", "age"]):
                grounded = True
                source = f"From the patient history you supplied: {patient_history[:200]}..."

        # 3. Role-based guardrail: patients cannot request unselected trials
        if user_role == "patient" and any(
            w in q_lower for w in ["other trial", "another study", "different trial", "all trials"]
        ):
            return QAAnswer(
                answer="I can only share information about the trials your care team has selected for you. "
                       "Please ask your clinician about other options.",
                source_passage="",
                source_nct_id=None,
                grounded=False,
                missing_info=False,
            )

        if not grounded:
            missing = True
            answer = (
                "I don't have enough information to answer that from the materials you've provided. "
                "Please ask your care team, or share the specific trial or record you'd like me to look at."
            )
        else:
            answer = (
                f"Based on the available information: {source}\n\n"
                "If you'd like more detail, please speak with your care team."
            )

        return QAAnswer(
            answer=answer,
            source_passage=source,
            source_nct_id=nct_id,
            grounded=grounded,
            missing_info=missing,
        )