"""Assessment chart rendering for POLES."""

import io
import textwrap

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Wedge, Circle


def render_assessment_graph(
    st, category_results, final, mandatory_threshold=0.5
):
    """Render a concentric-ring POLES assessment chart."""

    # ==================================================
    # GRAPH SETTINGS
    # ==================================================

    fig, ax = plt.subplots(figsize=(14, 14))
    ax.set_aspect("equal")
    ax.axis("off")

    # Outer ring: questions
    outer_radius = 6.0
    question_inner_radius = 4.5

    # Inner ring: categories
    category_outer_radius = 4.5
    category_inner_radius = 2.8

    # Central score
    total_radius = 2.8

    ax.set_xlim(-7.6, 7.6)
    ax.set_ylim(-7.6, 7.6)

    # Existing POLES palette
    palette = [
        "#F5222D",
        "#FF922B",
        "#FFD43B",
        "#8EDB45",
        "#00A86B",
    ]

    def score_color(score):
        """Map a normalized score to the existing POLES palette."""

        return (
            "#00A86B" if score > 0.85 else
            "#8EDB45" if score > 0.70 else
            "#FFD43B" if score > 0.50 else
            "#FF922B" if score > 0.30 else
            "#F5222D"
        )

    # ==================================================
    # ACTIVE CATEGORIES AND QUESTION POTENTIALS
    # ==================================================

    # Only categories with a positive percentage weight
    # are represented in the graph.
    active_categories = {
        cat: data
        for cat, data in category_results.items()
        if float(data.get("weight", 0)) > 0
        and float(data.get("max_score", 0)) > 0
    }

    category_info = []

    for cat, data in active_categories.items():

        # Active questions retain their original weighting logic.
        active_questions = [
            (j, w)
            for j, w in enumerate(data.get("wedges", []))
            if float(w.get("weight", 1)) > 0
        ]

        question_values = [
            float(w.get("weight", 1))
            * float(w.get("max_score", 1))
            for _, w in active_questions
        ]

        # IMPORTANT:
        # Category sector size depends ONLY on its percentage weight.
        # Number of questions and maximum category score do not
        # influence the category sector angle.
        category_potential = float(data.get("weight", 0))

        category_info.append({
            "name": cat,
            "data": data,
            "questions": active_questions,
            "question_values": question_values,
            "potential": category_potential,
        })

    # Total percentage weight of active categories.
    total_potential = sum(
        item["potential"] for item in category_info
    )

    # Start at 90 degrees and proceed counterclockwise.
    current_angle = 90.0

    # ==================================================
    # DRAW THE TWO RINGS
    # ==================================================

    for item in category_info:

        cat = item["name"]
        data = item["data"]
        questions = item["questions"]
        question_values = item["question_values"]
        category_potential = item["potential"]

        # Category angle depends exclusively on its percentage weight.
        category_span = (
            category_potential / total_potential * 360.0
            if total_potential > 0
            else 0
        )

        category_start = current_angle
        category_end = category_start + category_span
        category_mid = (category_start + category_end) / 2

        # ----------------------------------------------
        # INNER RING: CATEGORY
        # ----------------------------------------------

        category_score = float(data.get("score", 0))

        ax.add_patch(
            Wedge(
                (0, 0),
                category_outer_radius,
                category_start,
                category_end,
                width=(
                    category_outer_radius
                    - category_inner_radius
                ),
                facecolor=score_color(category_score),
                edgecolor="none",
                linewidth=0,
                antialiased=True,
            )
        )

        # ----------------------------------------------
        # OUTER RING: QUESTIONS
        # ----------------------------------------------

        question_angle = category_start
        questions_total = sum(question_values)

        for (j, w), value in zip(
            questions, question_values
        ):

            # Question sectors are distributed proportionally
            # within the angular space assigned to their category.
            question_span = (
                value / questions_total * category_span
                if questions_total > 0
                else 0
            )

            theta1 = question_angle
            theta2 = theta1 + question_span
            mid_angle = (theta1 + theta2) / 2

            # Question segment
            ax.add_patch(
                Wedge(
                    (0, 0),
                    outer_radius,
                    theta1,
                    theta2,
                    width=(
                        outer_radius - question_inner_radius
                    ),
                    facecolor=w.get("color", palette[2]),
                    edgecolor="none",
                    linewidth=0,
                    antialiased=True,
                )
            )

            # Question number
            if question_span >= 3.5:

                mid_rad = np.deg2rad(mid_angle)

                number_radius = (
                    question_inner_radius
                    + (outer_radius - question_inner_radius) * 0.55
                )

                ax.text(
                    number_radius * np.cos(mid_rad),
                    number_radius * np.sin(mid_rad),
                    str(j + 1),
                    ha="center",
                    va="center",
                    fontsize=12 if question_span >= 8 else 9,
                    fontweight="bold",
                    color="black",
                    bbox=dict(
                        boxstyle="circle,pad=0.24",
                        facecolor="white",
                        edgecolor="none",
                        alpha=0.94,
                    ),
                    zorder=6,
                )

            # Thin separator between questions
            if question_span > 0:

                boundary_rad = np.deg2rad(theta2)

                ax.plot(
                    [
                        question_inner_radius
                        * np.cos(boundary_rad),
                        outer_radius * np.cos(boundary_rad),
                    ],
                    [
                        question_inner_radius
                        * np.sin(boundary_rad),
                        outer_radius * np.sin(boundary_rad),
                    ],
                    color="black",
                    linewidth=1,
                    solid_capstyle="butt",
                    zorder=4,
                )

            question_angle = theta2

        # ----------------------------------------------
        # CATEGORY LABEL AND SCORE
        # ----------------------------------------------

        label_radius = (
            category_inner_radius + category_outer_radius
        ) / 2

        mid_rad = np.deg2rad(category_mid)

        label_x = label_radius * np.cos(mid_rad)
        label_y = label_radius * np.sin(mid_rad)

        # Estimate available width from the angular span.
        arc_length = (
            np.deg2rad(category_span) * label_radius
        )

        font_size = 9.5

        wrap_width = max(
            7,
            min(22, int(arc_length * 2.0))
        )

        category_label = "\n".join(
            textwrap.wrap(
                cat.upper(),
                width=wrap_width,
                break_long_words=False,
                break_on_hyphens=False,
            )
        )

        label_text = (
            f"{category_label}\n{category_score:.0%}"
        )

        ax.text(
            label_x,
            label_y,
            label_text,
            ha="center",
            va="center",
            fontsize=font_size,
            fontweight="bold",
            color="black",
            linespacing=1.15,
            zorder=7,
        )

        # ----------------------------------------------
        # THICK CATEGORY BOUNDARIES
        # ----------------------------------------------

        for boundary_angle in (
            category_start,
            category_end,
        ):

            boundary_rad = np.deg2rad(boundary_angle)

            ax.plot(
                [
                    category_inner_radius
                    * np.cos(boundary_rad),
                    outer_radius * np.cos(boundary_rad),
                ],
                [
                    category_inner_radius
                    * np.sin(boundary_rad),
                    outer_radius * np.sin(boundary_rad),
                ],
                color="black",
                linewidth=2.5,
                solid_capstyle="butt",
                zorder=8,
            )

        current_angle = category_end

    # ==================================================
    # SEPARATOR BETWEEN CATEGORY AND QUESTION RINGS
    # ==================================================

    ax.add_patch(
        Circle(
            (0, 0),
            category_outer_radius,
            fill=False,
            edgecolor="black",
            linewidth=2.5,
            zorder=9,
        )
    )

    # ==================================================
    # OUTER BORDER
    # ==================================================

    ax.add_patch(
        Circle(
            (0, 0),
            outer_radius,
            fill=False,
            edgecolor="black",
            linewidth=2.5,
            zorder=9,
        )
    )

    # ==================================================
    # CENTRAL SCORE
    # ==================================================

    total_color = score_color(final)

    ax.add_patch(
        Circle(
            (0, 0),
            total_radius,
            facecolor=total_color,
            edgecolor="black",
            linewidth=2.5,
            zorder=10,
        )
    )

    ax.text(
        0,
        0.20,
        f"{final:.0%}",
        ha="center",
        va="center",
        fontsize=32,
        fontweight="bold",
        color="black",
        zorder=11,
    )

    ax.text(
        0,
        -0.55,
        r"POL²ES SCORE",
        ha="center",
        va="center",
        fontsize=24,
        fontweight="bold",
        color="black",
        zorder=11,
    )

    fig.tight_layout()
    st.pyplot(fig)

    # ==================================================
    # MANDATORY CATEGORIES CHECK
    # ==================================================

    mandatory_failures = []

    for cat, data in active_categories.items():

        if data["score"] < mandatory_threshold:
            mandatory_failures.append(cat)

    passed = len(mandatory_failures) == 0

    st.header("Assessment Result")

    if passed:
        st.success(
            f"PASS - all active categories ≥ "
            f"{mandatory_threshold}"
        )
    else:
        st.error("FAIL - mandatory threshold not reached")
        st.write("Active categories below threshold:")

        for cat in mandatory_failures:
            st.write(f"- {cat}")

    # ==================================================
    # SAVE GRAPH
    # ==================================================

    img_buffer = io.BytesIO()

    fig.savefig(
        img_buffer,
        format="png",
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )

    img_buffer.seek(0)

    return fig, img_buffer, passed, mandatory_failures
