
"""Scoring and score-color helpers for POLES."""

import numpy as np
from matplotlib.colors import LinearSegmentedColormap, to_hex


ANSWER_PALETTE = [
    "#F5222D",
    "#FF922B",
    "#FFD43B",
    "#8EDB45",
    "#00A86B",
]


def get_answer_color(score_value, answers):
    """Assign a discrete color to an MCQ answer score."""

    all_scores = sorted(
        set(float(v) for v in answers.values())
    )

    if len(all_scores) == 1:
        return ANSWER_PALETTE[-1]

    rank = min(
        range(len(all_scores)),
        key=lambda i: abs(
            all_scores[i] - float(score_value)
        )
    )

    indices = np.linspace(
        0,
        len(ANSWER_PALETTE) - 1,
        len(all_scores)
    ).round().astype(int)

    return ANSWER_PALETTE[indices[rank]]


def get_numeric_color(score_value, max_score):
    """Assign a continuous red-to-green color to a numeric score."""

    if max_score <= 0:
        return ANSWER_PALETTE[0]

    normalized = float(
        np.clip(score_value / max_score, 0, 1)
    )

    cmap = LinearSegmentedColormap.from_list(
        "POLES",
        ANSWER_PALETTE
    )

    return to_hex(cmap(normalized))


def get_numeric_score(value, question):
    """
    Calculate a numeric-answer score using:
    - desirability: Derringer-Suich power function
    - log_linear: linear interpolation in logarithmic space
    - logarithmic: interpolation between anchor points
    - stepwise: interval-based scoring
    """

    value = float(value)
    mode = question.get("scoring_mode", "logarithmic")

    # ==========================================
    # DERRINGER-SUICH DESIRABILITY
    # ==========================================

    if mode == "desirability":

        target = float(question["target"])
        max_score = float(question.get("max_score", 5))
        exponent = float(question.get("exponent", 1.0))

        if exponent <= 0:
            raise ValueError("Exponent must be positive.")

        if "lower" in question:

            lower = float(question["lower"])

            if lower >= target:
                raise ValueError(
                    "lower must be smaller than target."
                )

            fraction = (value - lower) / (target - lower)

        elif "upper" in question:

            upper = float(question["upper"])

            if upper <= target:
                raise ValueError(
                    "upper must be greater than target."
                )

            fraction = (upper - value) / (upper - target)

        else:
            raise ValueError(
                "Desirability requires lower or upper."
            )

        desirability = (
            float(np.clip(fraction, 0.0, 1.0)) ** exponent
        )

        return float(max_score * desirability)

    # ==========================================
    # LOG-LINEAR
    # ==========================================

    if mode == "log_linear":

        worst = float(question["worst"])
        target = float(question["target"])
        max_score = float(question.get("max_score", 5))

        if worst <= 0 or target <= 0 or worst == target:
            raise ValueError(
                "worst and target must be positive and different."
            )

        if value <= 0:
            return max_score if target < worst else 0.0

        fraction = (
            np.log(value / worst)
            / np.log(target / worst)
        )

        return float(
            max_score * np.clip(fraction, 0.0, 1.0)
        )

    # ==========================================
    # LOGARITHMIC ANCHOR POINTS
    # ==========================================

    if mode == "logarithmic":

        points = question.get("score_points")

        if not points or len(points) < 2:
            raise ValueError(
                "At least two score_points are required."
            )

        if value <= 0:
            return float(points[0][1])

        x_values = [float(p[0]) for p in points]
        y_values = [float(p[1]) for p in points]

        if any(x <= 0 for x in x_values):
            raise ValueError(
                "Logarithmic input values must be positive."
            )

        if any(
            x_values[i] >= x_values[i + 1]
            for i in range(len(x_values) - 1)
        ):
            raise ValueError(
                "Input values must be strictly increasing."
            )

        max_score = float(
            question.get("max_score", max(y_values))
        )

        if any(
            y < 0 or y > max_score
            for y in y_values
        ):
            raise ValueError(
                "Scores must be between 0 and max_score."
            )

        return float(
            np.interp(
                np.log10(value),
                np.log10(x_values),
                y_values
            )
        )

    # ==========================================
    # STEPWISE
    # ==========================================

    elif mode == "stepwise":

        ranges = question.get("score_ranges")

        if not ranges:
            raise ValueError(
                "score_ranges are required for stepwise scoring."
            )

        for i, r in enumerate(ranges):

            lower = float(r["min"])
            upper = float(r["max"])
            score = float(r["score"])

            is_last = i == len(ranges) - 1

            if lower <= value < upper or (
                is_last and lower <= value <= upper
            ):
                return score

        raise ValueError(
            "Value does not belong to any score range."
        )

    else:

        raise ValueError(
            f"Unknown scoring mode: {mode}"
        )


def get_numeric_max_score(question):
    """Return the maximum score defined for a numeric question."""

    if "max_score" in question:
        return float(question["max_score"])

    mode = question.get(
        "scoring_mode",
        "logarithmic"
    )

    if mode in ("desirability", "log_linear"):
        return 5.0

    if mode == "logarithmic":
        return max(
            float(point[1])
            for point in question["score_points"]
        )

    if mode == "stepwise":
        return max(
            float(interval["score"])
            for interval in question["score_ranges"]
        )

    raise ValueError(
        f"Unknown scoring_mode '{mode}'."
    )


def category_label(
    score,
    threshold=0.5,
    good=0.8
):

    if score >= good:
        return "Excellent"

    elif score >= threshold:
        return "Good"

    return "Below threshold"
