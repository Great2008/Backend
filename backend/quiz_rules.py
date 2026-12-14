"""Quiz and reward settings. Change the numbers here. No database or web code."""
QUIZ_SIZE = 10
SECONDS_PER_QUESTION = 90
GRACE_SECONDS = 30          # allowance for slow networks
PASS_MARK = 0.70
MIN_QUESTIONS_FOR_POINTS = 5
POINTS_PER_PASS = 10
DAILY_POINTS_CAP = 50
RETRY_COOLDOWN_HOURS = 6    # a retake sooner than this earns nothing, as answers were just shown
MAX_CHALLENGES = 2


def reward(correct: int, total: int, *, late: bool, recent_retake: bool, earned_today: int) -> tuple[int, str]:
    """Returns (points, reason shown to the student)."""
    if total == 0 or correct / total < PASS_MARK:
        return 0, "below_pass_mark"
    if late:
        return 0, "time_expired"
    if total < MIN_QUESTIONS_FOR_POINTS:
        return 0, "too_few_questions"
    if recent_retake:
        return 0, "retaken_too_soon"
    points = min(POINTS_PER_PASS, DAILY_POINTS_CAP - earned_today)
    if points <= 0:
        return 0, "daily_cap_reached"
    return points, "awarded"

# Mock exams. Full size follows the UTME pattern: confirm against the current JAMB brochure.
MOCK_SIZES = {
    "short": {"english": 6, "other": 4, "minutes": 12},
    "full": {"english": 60, "other": 40, "minutes": 120},
}
