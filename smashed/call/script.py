"""Everything said on a call that is not Ruth's answer to a question."""

from smashed.core.case import Case

INSPECTOR = "Inspector Cole"


def opening(case: Case, *, attempt: int, recorded: bool) -> tuple[str, ...]:
    notice = "This is a game with AI voices, and the call is recorded."
    if not recorded:
        notice = "This is a game with AI voices."
    lines = [
        notice,
        f"{INSPECTOR} here. {case.summary}",
        "Ask her what happened. When you have enough, say: that's all.",
    ]
    if attempt > 1:
        lines[1] = f"{INSPECTOR} here. Good, you're back. {case.summary}"
    return tuple(lines)


def first_words(case: Case) -> tuple[str, ...]:
    return ("Hello? Yes, this is Ruth.", *case.first_statement)


NUDGES = (
    "Are you still there? You can ask me anything about it.",
    "Hello? I'm still here, if you want to ask me something.",
)
GREETING = "Yes, I'm here. What do you want to know?"

FINAL_REQUEST = {
    "goodbye": "Thank you. Ruth, one more time, from the start. What did you see?",
    "questions": "That's all the time we have. Ruth, one more time. What did you see?",
    "time": "That's all the time we have. Ruth, one more time. What did you see?",
    "silence": "It's gone quiet, so let's finish. Ruth, one more time. What did you see?",
}


def farewell(code: str, *, clean: bool) -> tuple[str, ...]:
    spaced = ", ".join(code[:3]) + "... " + ", ".join(code[3:])
    again = "Call back for a new case." if clean else "Call back, and ask her better."
    return (
        f"Your case number is {spaced}. Type it in on our site to see her two statements.",
        again,
    )
