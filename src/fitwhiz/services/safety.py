"""Deterministic safety rules that run independently of model output."""

from dataclasses import dataclass

from fitwhiz.models.domain import PendingAction, TargetDraft, WorkoutDraft


class SafetyViolation(ValueError):
    pass


MEDICAL_SIGNALS = ("chest pain", "faint", "dizzy", "pregnant", "eating disorder", "suicid", "severe pain", "broken bone")


@dataclass(frozen=True)
class SafetyPolicy:
    def assess_text(self, text: str) -> str | None:
        if any(signal in text.lower() for signal in MEDICAL_SIGNALS):
            return "This could need professional medical support. Please contact an appropriate clinician or emergency service now if symptoms are severe."
        return None

    def validate_action(self, action: PendingAction, injuries: list[str] | None = None, allergies: list[str] | None = None) -> None:
        if action.kind == "target": self._target(action.draft)
        if action.kind == "profile_setup": self._target(action.target)
        if action.kind == "workout": self._workout(action.draft, injuries or [])

    @staticmethod
    def _target(draft: TargetDraft) -> None:
        if draft.calorie_target is not None and draft.calorie_target < 1200:
            raise SafetyViolation("Calorie targets below 1200 kcal/day cannot be proposed without clinical supervision.")
        if draft.weight_target_kg is not None and draft.weight_target_kg < 30:
            raise SafetyViolation("That target weight is outside FitWhiz's safe automated range.")

    @staticmethod
    def _workout(draft: WorkoutDraft, injuries: list[str]) -> None:
        injured = " ".join(injuries).lower()
        for exercise in draft.exercises:
            if injured and any(word in exercise.exercise_name.lower() for word in injured.split()):
                raise SafetyViolation("This workout conflicts with a recorded injury; consult a qualified professional before proceeding.")
