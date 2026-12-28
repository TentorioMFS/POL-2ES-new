
import streamlit as st
from poles_scoring import (
    get_answer_color, get_numeric_color, get_numeric_score,
    get_numeric_max_score, category_label
)
from poles_report import render_pdf_export
from poles_visualization import render_assessment_graph
from poles_questionnaire import load_categories
import matplotlib.pyplot as plt
import numpy as np
import json
import os
import zlib
import io
import pandas as pd
from datetime import datetime
import base64
import html
import textwrap
from matplotlib.patches import Wedge, Circle
from matplotlib.colors import LinearSegmentedColormap, to_hex

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    KeepTogether
)
from reportlab.lib import colors as pdfcolors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import cm
from reportlab.lib.pagesizes import A4

from PIL import Image as PILImage, ImageDraw, ImageFont


# ==================================================
# CONFIG
# ==================================================

st.set_page_config(
    page_title="POL²ES",
    layout="wide"
)

# Initialize saved assessment history
if "assessments" not in st.session_state:
    st.session_state.assessments = []

# Initialize current assessment version
if "assessment_version" not in st.session_state:
    st.session_state.assessment_version = 0

APP_DIR = os.path.dirname(os.path.abspath(__file__))

PRIMARY_COLOR = "#1F4E8C"
MANDATORY_THRESHOLD = 0.5

ANSWER_PALETTE = [
    "#F5222D",
    "#FF922B",
    "#FFD43B",
    "#8EDB45",
    "#00A86B"
]


# ==================================================
# QUESTIONS LOAD
# ==================================================

QUESTION_FILE = os.environ.get("POLES_QUESTIONS", "question1_formula.json")
path = os.path.join(APP_DIR, QUESTION_FILE)

try:
    with open(path, encoding="utf-8") as f:
        raw_data = json.load(f)

except FileNotFoundError:
    st.error(f"Questionnaire file not found: {path}")
    st.stop()

except json.JSONDecodeError as exc:
    st.error(f"Invalid JSON in {QUESTION_FILE}: {exc}")
    st.stop()


# ==================================================
# POL²ES HEADER
# ==================================================

header_path = os.path.join(APP_DIR, "POL2ESlogonew.png")

st.image(header_path, width=650)

st.markdown(
    """
    <div style="
        border-bottom: 3px solid #1F4E8C;
        padding-bottom: 15px;
        margin-bottom: 20px;
    ">
        <div style="
            font-size: 17px;
            font-weight: 600;
            color: #1F4E8C;
        ">
            Phase Overview for Liquid–Liquid Extraction Systems
        </div>
        <div style="
            font-size: 14px;
            color: #666666;
            margin-top: 5px;
        ">
            Preliminary assessment of extraction systems at laboratory scale
        </div>
    </div>
    """,
    unsafe_allow_html=True
)


# ==================================================
# ASSESSMENT NAME
# ==================================================

assessment_name = st.text_input(
    "Assessment name",
    value="Assessment",
    key="assessment_name_input"
)


# ==================================================
# PHASE SELECTION
# ==================================================

selected_phase = st.radio(
    "Which phase do you want to assess?",
    options=[
        "Organic phase",
        "Aqueous phase",
        "Organic + Aqueous phase"
    ],
    horizontal=True,
    key="selected_phase"
)


# ==================================================
# LOAD CATEGORIES
# ==================================================

try:
    CATEGORIES = load_categories(raw_data, selected_phase)

except ValueError as e:
    st.warning(str(e))
    st.stop()


# ==================================================
# RESET CURRENT ASSESSMENT
# ==================================================

def reset_current_assessment():

    # Changing the version creates new widget keys,
    # resetting the current assessment without deleting history.
    st.session_state.assessment_version += 1


def _weight_control(**kwargs):
    """Weight selector; clicking the selected value keeps the default."""
    value = st.segmented_control(**kwargs)
    return 3 if value is None else value


question_details = []
category_results = {}

col_reset, col_empty = st.columns([1, 5])

with col_reset:

    st.button(
        "Reset current assessment",
        on_click=reset_current_assessment,
        type="secondary",
        use_container_width=True
    )

st.divider()


# ==================================================
# ASSESSMENT COMPLETION TRACKING
# ==================================================

total_questions = 0
answered_questions = 0

progress_placeholder = st.empty()


# ==================================================
# UI AND QUESTION SCORING
# ==================================================

for category, category_content in CATEGORIES.items():

    st.header(category)

    # ==========================================
    # CATEGORY-LEVEL GATE
    # ==========================================

    if (
        isinstance(category_content, dict)
        and category_content.get("type") == "category_gate"
    ):

        total_questions += 1

        gate_answer = st.radio(
            category_content["question"],
            category_content.get("options", ["No", "Yes"]),
            index=None,
            key=(
                f"category_gate_{category}_"
                f"{st.session_state.assessment_version}"
            )
        )

        if gate_answer is not None:
            answered_questions += 1

        enabled_value = category_content.get(
            "enabled_value", "Yes"
        )

        # If not enabled, exclude the category.
        if gate_answer != enabled_value:

            st.caption(
                "Ligand synthesis is not required. "
                "This category is excluded from the assessment."
            )

            continue

        questions = list(
            category_content.get("questions", [])
        )

    else:

        # Work on a local copy of the JSON configuration.
        questions = list(category_content)

    score = 0.0
    max_score = 0.0
    wedge_data = []

    # ==========================================
    # QUESTION LOOP
    # ==========================================

    for idx, q in enumerate(questions):

        if not isinstance(q, dict):
            continue

        qtype = q.get("type", "mcq")

        # Stable widget id: unique per phase and question text.
        qid = (
            f"{selected_phase}_"
            f"{zlib.crc32(str(q.get('question', idx)).encode()):08x}"
        )

        # ======================================
        # BRANCH GATE
        # ======================================

        if qtype == "branch_gate":

            total_questions += 1

            choice = st.radio(
                q["question"],
                q["options"],
                index=None,
                key=(
                    f"branch_gate_{category}_{qid}_"
                    f"{st.session_state.assessment_version}"
                )
            )

            if choice is not None:

                answered_questions += 1

                branch_questions = q["branches"].get(
                    choice, []
                )

                # Add selected questions to the local list.
                questions.extend(branch_questions)

            continue

        # ======================================
        # MCQ
        # ======================================

        elif qtype == "mcq":

            col1, col2 = st.columns([8.5, 2.5])

            with col1:

                total_questions += 1

                choice = st.radio(
                    q["question"],
                    list(q["answers"]),
                    index=None,
                    key=(
                        f"{category}_{qid}_"
                        f"{st.session_state.assessment_version}"
                    )
                )

                if choice is not None:
                    answered_questions += 1

            with col2:

                weight = _weight_control(
                    label="Weight",
                    options=[0, 1, 2, 3, 4, 5],
                    default=3,
                    key=(
                        f"w_{category}_{qid}_"
                        f"{st.session_state.assessment_version}"
                    )
                )

            if choice is not None:

                score_value = float(
                    q["answers"][choice]
                )

                color = get_answer_color(
                    score_value,
                    q["answers"]
                )

                max_value = float(
                    max(q["answers"].values())
                )

                wedge_data.append({
                    "color": color,
                    "weight": float(weight),
                    "max_score": max_value
                })

                score += score_value * weight
                max_score += max_value * weight

                question_details.append({
                    "category": category,
                    "question": q["question"],
                    "answer": choice,
                    "score": score_value,
                    "max_score": max_value,
                    "weight": weight
                })

        # ======================================
        # NUMERIC OPEN ANSWER
        # ======================================

        elif qtype == "numeric":

            col1, col2 = st.columns([8.5, 2.5])

            with col1:

                total_questions += 1

                value = st.number_input(
                    q["question"],
                    min_value=float(q["value_min"]),
                    max_value=float(q["value_max"]),
                    value=None,
                    step=float(q.get("step", 1)),
                    key=(
                        f"numeric_{category}_{qid}_"
                        f"{st.session_state.assessment_version}"
                    ),
                    placeholder="Enter a value"
                )

                if value is not None:
                    answered_questions += 1

            with col2:

                weight = _weight_control(
                    label="Weight",
                    options=[0, 1, 2, 3, 4, 5],
                    default=3,
                    key=(
                        f"w_numeric_{category}_{qid}_"
                        f"{st.session_state.assessment_version}"
                    )
                )

            if value is not None:

                try:
                    st.write("STEP 1: get_numeric_score")

                    score_value = get_numeric_score(value, q)

                    st.write("STEP 1 OK:", score_value)

                    st.write("STEP 2: get_numeric_max_score")

                    max_value = get_numeric_max_score(q)

                    st.write("STEP 2 OK:", max_value)

                    st.write("STEP 3: get_numeric_color")

                    color = get_numeric_color(score_value, max_value)

                    st.write("STEP 3 OK:", color)
                    
                    
                    score_value = get_numeric_score(
                        value, q
                    )

                    max_value = get_numeric_max_score(q)

                    color = get_numeric_color(
                        score_value, max_value
                    )

                    wedge_data.append({
                        "color": color,
                        "weight": float(weight),
                        "max_score": float(max_value)
                    })

                    score += score_value * weight
                    max_score += max_value * weight

                    question_details.append({
                        "category": category,
                        "question": q["question"],
                        "answer": value,
                        "score": score_value,
                        "max_score": max_value,
                        "weight": weight
                    })

                    st.caption(
                        f"Assigned score: {score_value:.3f} / "
                        f"{max_value:.3f}"
                    )

                except (
                    KeyError,
                    ValueError,
                    TypeError
                ) as exc:

                    st.error(
                        f"Numeric question configuration error: {exc}"
                    )

        # ======================================
        # GATE
        # ======================================

        elif qtype == "gate":

            total_questions += 1

            gate = st.radio(
                q["question"],
                ["No", "Yes"],
                index=None,
                key=(
                    f"gate_{category}_{qid}_"
                    f"{st.session_state.assessment_version}"
                )
            )

            if gate is not None:
                answered_questions += 1

            if gate == "Yes":

                subq = q["sub_question"]

                sub_questions = (
                    subq if isinstance(subq, list)
                    else [subq]
                )

                for sub_idx, current_subq in enumerate(
                    sub_questions
                ):

                    suffix = (
                        f"_{sub_idx}"
                        if len(sub_questions) > 1
                        else ""
                    )

                    # ----------------------------------
                    # NUMERIC SUB-QUESTION
                    # ----------------------------------

                    if isinstance(current_subq, dict):

                        subq_type = current_subq.get(
                            "type", "numeric"
                        )

                        if subq_type == "numeric":

                            col1, col2 = st.columns(
                                [8.5, 2.5]
                            )

                            with col1:

                                total_questions += 1

                                value = st.number_input(
                                    current_subq["question"],
                                    min_value=float(
                                        current_subq["value_min"]
                                    ),
                                    max_value=float(
                                        current_subq["value_max"]
                                    ),
                                    value=None,
                                    step=float(
                                        current_subq.get("step", 1)
                                    ),
                                    key=(
                                        f"gate_numeric_{category}_"
                                        f"{qid}{suffix}_"
                                        f"{st.session_state.assessment_version}"
                                    ),
                                    placeholder="Enter a value"
                                )

                                if value is not None:
                                    answered_questions += 1

                            with col2:

                                weight = _weight_control(
                                    label="Weight",
                                    options=[0, 1, 2, 3, 4, 5],
                                    default=3,
                                    key=(
                                        f"w_gate_numeric_{category}_"
                                        f"{qid}{suffix}_"
                                        f"{st.session_state.assessment_version}"
                                    )
                                )

                            if value is not None:

                                try:

                                    score_value = get_numeric_score(
                                        value, current_subq
                                    )

                                    max_value = get_numeric_max_score(
                                        current_subq
                                    )

                                    color = get_numeric_color(
                                        score_value, max_value
                                    )

                                    wedge_data.append({
                                        "color": color,
                                        "weight": float(weight),
                                        "max_score": float(max_value)
                                    })

                                    score += score_value * weight
                                    max_score += max_value * weight

                                    question_details.append({
                                        "category": category,
                                        "question": current_subq["question"],
                                        "answer": value,
                                        "score": score_value,
                                        "max_score": max_value,
                                        "weight": weight
                                    })

                                    st.caption(
                                        f"Assigned score: {score_value:.3f} / "
                                        f"{max_value:.3f}"
                                    )

                                except (
                                    KeyError,
                                    ValueError,
                                    TypeError
                                ) as exc:

                                    st.error(
                                        "Numeric gate configuration error: "
                                        f"{exc}"
                                    )

                        else:

                            st.error(
                                "Unsupported gate sub-question type: "
                                f"{subq_type}"
                            )

                    # ----------------------------------
                    # MCQ SUB-QUESTION
                    # ----------------------------------

                    else:

                        col1, col2 = st.columns(
                            [8.5, 2.5]
                        )

                        with col1:

                            total_questions += 1

                            choice = st.radio(
                                current_subq,
                                list(q["answers"]),
                                index=None,
                                key=(
                                    f"sub_{category}_"
                                    f"{qid}{suffix}_"
                                    f"{st.session_state.assessment_version}"
                                )
                            )

                            if choice is not None:
                                answered_questions += 1

                        with col2:

                            weight = _weight_control(
                                label="Weight",
                                options=[0, 1, 2, 3, 4, 5],
                                default=3,
                                key=(
                                    f"w_gate_{category}_"
                                    f"{qid}{suffix}_"
                                    f"{st.session_state.assessment_version}"
                                )
                            )

                        if choice is not None:

                            score_value = float(
                                q["answers"][choice]
                            )

                            color = get_answer_color(
                                score_value,
                                q["answers"]
                            )

                            max_value = float(
                                max(q["answers"].values())
                            )

                            wedge_data.append({
                                "color": color,
                                "weight": float(weight),
                                "max_score": max_value
                            })

                            score += score_value * weight
                            max_score += max_value * weight

                            question_details.append({
                                "category": category,
                                "question": current_subq,
                                "answer": choice,
                                "score": score_value,
                                "max_score": max_value,
                                "weight": weight
                            })

        else:

            st.warning(
                f"Unsupported question type: {qtype}"
            )

    # ==========================================
    # CATEGORY SCORE
    # ==========================================

    normalized = (
        score / max_score
        if max_score > 0
        else 0.0
    )

    category_results[category] = {
        "score": normalized,
        "raw_score": score,
        "max_score": max_score,
        "weight": 0.0,
        "wedges": wedge_data
    }

    st.metric(
        "Category score",
        f"{normalized:.3f}"
    )


# ==================================================
# ASSESSMENT COMPLETION
# ==================================================

completion = (
    answered_questions / total_questions
    if total_questions > 0
    else 0
)

with progress_placeholder.container():

    st.subheader("Assessment progress")

    col1, col2 = st.columns([3, 1])

    with col1:
        st.progress(completion)

    with col2:
        st.markdown(
            f"**{answered_questions} / {total_questions}**"
        )

    st.caption(
        f"{completion:.0%} of displayed questions completed"
    )


# ==================================================
# CATEGORY WEIGHTING
# ==================================================

st.header("Category weighting")

st.caption(
    "Assign a percentage weight to each category. "
    "The total must equal 100%."
)

active_categories = list(category_results.keys())

weight_signature = (
    selected_phase,
    tuple(active_categories),
    st.session_state.assessment_version
)

# Initialize equal weights when the phase, category
# configuration or assessment version changes.
if st.session_state.get("_category_weight_signature") != weight_signature:

    n_categories = len(active_categories)

    if n_categories > 0:

        equal_weight = round(100.0 / n_categories, 2)

        initial_weights = [
            equal_weight
            for _ in range(n_categories - 1)
        ]

        initial_weights.append(
            round(100.0 - sum(initial_weights), 2)
        )

        for category, weight in zip(
            active_categories,
            initial_weights
        ):

            st.session_state[
                f"category_weight_{selected_phase}_{category}_"
                f"{st.session_state.assessment_version}"
            ] = weight

    st.session_state[
        "_category_weight_signature"
    ] = weight_signature


for category in active_categories:

    weight_key = (
        f"category_weight_{selected_phase}_{category}_"
        f"{st.session_state.assessment_version}"
    )

    col1, col2 = st.columns([8, 2])

    with col1:
        st.write(category)

    with col2:

        category_weight = st.number_input(
            "Weight (%)",
            min_value=0.0,
            max_value=100.0,
            step=0.01,
            format="%.2f",
            key=weight_key
        )

    category_results[category]["weight"] = category_weight


total_category_weight = sum(
    data["weight"]
    for data in category_results.values()
)

weights_valid = abs(
    total_category_weight - 100.0
) < 0.001

st.divider()

col1, col2 = st.columns(2)

with col1:

    st.metric(
        "Total category weight",
        f"{total_category_weight:.2f}%"
    )

with col2:

    if weights_valid:
        st.success("Weight distribution valid")
    else:
        st.warning(
            "Category weights must sum to exactly 100%."
        )


# ==================================================
# FINAL SCORE
# ==================================================

st.header("Final Score")

complete = (
    weights_valid
    and answered_questions >= total_questions
)

if weights_valid:

    # Categories without any scored question (no answers, or all
    # question weights equal to 0) are excluded and the remaining
    # category weights are renormalised.
    scored = {
        key: data
        for key, data in category_results.items()
        if data["max_score"] > 0
    }
    excluded = [
        key for key in category_results if key not in scored
    ]
    scored_weight = sum(d["weight"] for d in scored.values())

    if scored_weight > 0:
        final = sum(
            d["score"] * d["weight"] for d in scored.values()
        ) / scored_weight
    else:
        final = None

    if final is not None:
        st.metric(
            "Score" if complete else "Provisional score",
            f"{final:.3f}"
        )

    if excluded and answered_questions >= total_questions:
        st.caption(
            "Categories without scored questions were excluded "
            "and the remaining weights renormalised: "
            + ", ".join(excluded)
        )

else:

    final = None

    st.warning(
        "The final score will be available when "
        "category weights sum to 100%."
    )

if weights_valid and not complete:
    st.warning(
        "Answer all displayed questions to obtain the final "
        "score, the graph and the report."
    )


# ==================================================
# SAVE SESSION
# ==================================================

if st.button(
    "Save evaluation",
    disabled=(not complete or final is None)
):

    record = {
        "name": assessment_name,
        "phase": selected_phase,
        "score": final,
        "categories": {
            key: round(data["score"], 3)
            for key, data in category_results.items()
        },
        "weights": {
            key: data["weight"]
            for key, data in category_results.items()
        },
        "timestamp": datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    }

    st.session_state.assessments.append(record)

    st.success("Saved")


# ==================================================
# GRAPH AND PDF REPORT
# ==================================================

if complete and final is not None:

    fig, img_buffer, passed, mandatory_failures = render_assessment_graph(
        st,
        category_results,
        final,
        MANDATORY_THRESHOLD
    )

    st.download_button(
        label="Download results as PNG",
        data=img_buffer.getvalue(),
        file_name=f"POL²ES_{assessment_name}.png",
        mime="image/png"
    )

    render_pdf_export(
        st,
        assessment_name,
        final,
        category_results,
        question_details,
        fig,
        img_buffer,
        PRIMARY_COLOR,
        MANDATORY_THRESHOLD,
        APP_DIR
    )


# ==================================================
# SESSION HISTORY TABLE
# ==================================================

if len(st.session_state.assessments) > 0:

    st.header("Assessment history")

    rows = []

    for assessment in st.session_state.assessments:

        row = {
            "Sample": assessment["name"],
            "Total Score": round(
                assessment["score"],
                3
            ),
            "Timestamp": assessment["timestamp"]
        }

        for cat, cat_score in assessment["categories"].items():
            row[cat] = round(cat_score, 3)

        rows.append(row)

    history_df = pd.DataFrame(rows)

    st.dataframe(
        history_df,
        use_container_width=True
    )




# ==================================================
# ASSESSMENT COMPARISON
# ==================================================

if len(st.session_state.assessments) >= 2:

    st.header("Assessment comparison")

    # Maximum number of assessments to compare
    max_comparisons = st.selectbox(
        "Maximum number of assessments to compare",
        options=[2, 3, 4],
        index=2
    )

    # Create unique labels for each assessment
    assessment_labels = {
        f"{i + 1}. {a['name']}": a
        for i, a in enumerate(st.session_state.assessments)
    }

    # Select assessments
    selected_labels = st.multiselect(
        "Select assessments to compare",
        options=list(assessment_labels.keys()),
        max_selections=max_comparisons
    )

    if len(selected_labels) >= 2:

        selected_assessments = [
            assessment_labels[label]
            for label in selected_labels
        ]

        # ------------------------------------------
        # COMPATIBILITY CHECKS
        # ------------------------------------------

        phases = {
            a.get("phase")
            for a in selected_assessments
        }

        reference_categories = list(
            selected_assessments[0]["categories"].keys()
        )

        compatible_categories = all(
            list(a["categories"].keys()) == reference_categories
            for a in selected_assessments
        )

        if None in phases:

            st.warning(
                "Some assessments do not contain phase information. "
                "Please save them again before comparing."
            )

        elif len(phases) > 1:

            st.warning(
                "Only assessments referring to the same phase "
                "can be compared."
            )

        elif not compatible_categories:

            st.warning(
                "The selected assessments have different category "
                "structures and cannot be compared."
            )

        else:

            # ------------------------------------------
            # COMMON SETTINGS
            # ------------------------------------------

            n_categories = len(reference_categories)

            markers = ["o", "s", "^", "D"]
            linestyles = ["-", "--", "-.", ":"]

            # ------------------------------------------
            # COMPARISON TABLE
            # ------------------------------------------

            comparison_rows = []

            base_assessment = selected_assessments[0]
            base_label = selected_labels[0]

            for cat in reference_categories:

                row = {
                    "Category": cat
                }

                # Scores for all selected assessments
                for label, assessment in zip(
                    selected_labels,
                    selected_assessments
                ):

                    row[label] = round(
                        assessment["categories"][cat],
                        3
                    )

                # Delta relative to the first assessment
                for label, assessment in zip(
                    selected_labels[1:],
                    selected_assessments[1:]
                ):

                    row[f"Δ vs {base_label} ({label})"] = round(
                        assessment["categories"][cat]
                        - base_assessment["categories"][cat],
                        3
                    )

                comparison_rows.append(row)

            comparison_df = pd.DataFrame(comparison_rows)

            st.subheader("Category score comparison")

            st.dataframe(
                comparison_df,
                use_container_width=True,
                hide_index=True
            )

            # ------------------------------------------
            # INTERACTIVE RADAR CHART
            # ------------------------------------------

            if n_categories >= 2:

                angles = np.linspace(
                    0,
                    2 * np.pi,
                    n_categories,
                    endpoint=False
                )

                angles_closed = np.append(
                    angles,
                    angles[0]
                )

                fig_compare, ax_compare = plt.subplots(
                    figsize=(6, 6),
                    subplot_kw={"polar": True}
                )

                ax_compare.set_theta_offset(np.pi / 2)
                ax_compare.set_theta_direction(-1)

                # Radar position
                ax_compare.set_position(
                    [0.25, 0.27, 0.50, 0.50]
                )

                for i, (label, assessment) in enumerate(
                    zip(selected_labels, selected_assessments)
                ):

                    values = [
                        float(assessment["categories"][cat])
                        for cat in reference_categories
                    ]

                    values_closed = values + [values[0]]

                    ax_compare.plot(
                        angles_closed,
                        values_closed,
                        linewidth=1.8,
                        linestyle=linestyles[i],
                        marker=markers[i],
                        markersize=4,
                        label=assessment["name"]
                    )

                # Category labels
                category_wrap_width = (
                    15 if n_categories <= 6
                    else 12 if n_categories <= 10
                    else 10
                )

                wrapped_categories = [
                    "\n".join(
                        textwrap.wrap(
                            cat,
                            width=category_wrap_width
                        )
                    )
                    for cat in reference_categories
                ]

                ax_compare.set_xticks(angles)

                ax_compare.set_xticklabels(
                    wrapped_categories,
                    fontsize=(
                        8 if n_categories <= 8
                        else 7
                    ),
                    linespacing=1.2
                )

                ax_compare.tick_params(
                    axis="x",
                    pad=19
                )

                # Radial axis
                ax_compare.set_ylim(0, 1)

                ax_compare.set_yticks(
                    [0.2, 0.4, 0.6, 0.8, 1.0]
                )

                ax_compare.set_yticklabels(
                    ["0.2", "0.4", "0.6", "0.8", "1.0"],
                    fontsize=7
                )

                ax_compare.set_rlabel_position(0)

                ax_compare.grid(
                    True,
                    linestyle="-",
                    linewidth=0.6,
                    alpha=0.5
                )

                ax_compare.spines["polar"].set_linewidth(0.8)

                # Legend below the radar
                ax_compare.legend(
                    loc="upper center",
                    bbox_to_anchor=(0.5, -0.17),
                    ncol=2,
                    fontsize=7,
                    frameon=False
                )

                fig_compare.subplots_adjust(
                    left=0.06,
                    right=0.94,
                    top=0.94,
                    bottom=0.17
                )

                st.subheader("Radar chart comparison")

                col_left, col_center, col_right = st.columns(
                    [1, 2, 1]
                )

                with col_center:

                    st.pyplot(
                        fig_compare,
                        use_container_width=False
                    )

                plt.close(fig_compare)

            else:

                st.info(
                    "A radar chart requires at least two categories."
                )

            # ------------------------------------------
            # PRINTABLE COMPARISON IMAGE
            # ------------------------------------------

            st.divider()

            st.subheader("Printable comparison")

            # A4 landscape dimensions (inches)
            fig_print = plt.figure(
                figsize=(11.69, 8.27),
                facecolor="white"
            )

            # --------------------------------------
            # HEADER AND LOGO
            # --------------------------------------

            logo_ax = fig_print.add_axes(
                [0.40, 0.895, 0.20, 0.065]
            )

            logo_ax.axis("off")

            try:

                with PILImage.open(header_path) as logo_image:

                    logo_ax.imshow(
                        logo_image.copy()
                    )

            except (FileNotFoundError, OSError):

                logo_ax.text(
                    0.5,
                    0.5,
                    "POL²ES",
                    ha="center",
                    va="center",
                    fontsize=24,
                    fontweight="bold",
                    color=PRIMARY_COLOR
                )

            # Main title
            fig_print.text(
                0.5,
                0.855,
                "Assessment comparison",
                ha="center",
                va="center",
                fontsize=17,
                fontweight="bold",
                color=PRIMARY_COLOR
            )

            # Phase and number of assessments
            phase_label = selected_assessments[0]["phase"]

            fig_print.text(
                0.5,
                0.815,
                f"{phase_label}  |  "
                f"{len(selected_assessments)} assessments",
                ha="center",
                va="center",
                fontsize=10,
                color="#555555"
            )

            # Header separator
            fig_print.add_artist(
                plt.Line2D(
                    [0.05, 0.95],
                    [0.785, 0.785],
                    transform=fig_print.transFigure,
                    color=PRIMARY_COLOR,
                    linewidth=1.5
                )
            )

            # --------------------------------------
            # SECTION TITLES
            # --------------------------------------

            fig_print.text(
                0.265,
                0.745,
                "Category score comparison",
                ha="center",
                va="center",
                fontsize=12,
                fontweight="bold",
                color=PRIMARY_COLOR
            )

            fig_print.text(
                0.745,
                0.745,
                "Summary of assessment scores",
                ha="center",
                va="center",
                fontsize=12,
                fontweight="bold",
                color=PRIMARY_COLOR
            )

            # --------------------------------------
            # LEFT SIDE: PRINTABLE RADAR CHART
            # --------------------------------------

            if n_categories >= 2:

                ax_print = fig_print.add_axes(
                    [0.085, 0.185, 0.365, 0.425],
                    projection="polar"
                )

                ax_print.set_theta_offset(np.pi / 2)
                ax_print.set_theta_direction(-1)

                for i, (label, assessment) in enumerate(
                    zip(selected_labels, selected_assessments)
                ):

                    values = [
                        float(assessment["categories"][cat])
                        for cat in reference_categories
                    ]

                    values_closed = values + [values[0]]

                    ax_print.plot(
                        angles_closed,
                        values_closed,
                        linewidth=1.8,
                        linestyle=linestyles[i],
                        marker=markers[i],
                        markersize=4.5,
                        label=assessment["name"]
                    )

                # Category labels
                print_wrap_width = (
                    17 if n_categories <= 6
                    else 14 if n_categories <= 10
                    else 11
                )

                ax_print.set_xticks(angles)

                ax_print.set_xticklabels(
                    [
                        "\n".join(
                            textwrap.wrap(
                                cat,
                                width=print_wrap_width
                            )
                        )
                        for cat in reference_categories
                    ],
                    fontsize=(
                        8 if n_categories <= 8
                        else 7
                    ),
                    linespacing=1.15
                )

                ax_print.tick_params(
                    axis="x",
                    pad=15
                )

                # Radial axis
                ax_print.set_ylim(0, 1)

                ax_print.set_yticks(
                    [0.2, 0.4, 0.6, 0.8, 1.0]
                )

                ax_print.set_yticklabels(
                    ["0.2", "0.4", "0.6", "0.8", "1.0"],
                    fontsize=7
                )

                ax_print.set_rlabel_position(0)

                ax_print.grid(
                    True,
                    linestyle="-",
                    linewidth=0.7,
                    alpha=0.5
                )

                ax_print.spines["polar"].set_linewidth(0.8)

                # Legend placed separately from the radar
                handles, legend_labels = ax_print.get_legend_handles_labels()

                fig_print.legend(
                    handles,
                    legend_labels,
                    loc="lower center",
                    bbox_to_anchor=(0.265, 0.115),
                    ncol=2,
                    fontsize=8,
                    frameon=False,
                    columnspacing=1.8,
                    handlelength=2.2
                )

            else:

                ax_print = fig_print.add_axes(
                    [0.085, 0.185, 0.365, 0.425]
                )

                ax_print.axis("off")

                ax_print.text(
                    0.5,
                    0.5,
                    "A radar chart requires at least two categories.",
                    ha="center",
                    va="center",
                    fontsize=10
                )

            # --------------------------------------
            # RIGHT SIDE: SUMMARY TABLE
            # --------------------------------------

            table_ax = fig_print.add_axes(
                [0.525, 0.175, 0.43, 0.535]
            )

            table_ax.axis("off")

            # --------------------------------------
            # TABLE CONTENT
            # --------------------------------------

            # Adapt header wrapping to the number of assessments
            header_wrap_width = {
                2: 15,
                3: 11,
                4: 9
            }.get(len(selected_assessments), 9)

            column_labels = ["Category"] + [
                textwrap.fill(
                    assessment["name"],
                    width=header_wrap_width
                )
                for assessment in selected_assessments
            ]

            # Category scores
            table_data = []

            category_line_counts = []

            for cat in reference_categories:

                wrapped_category = textwrap.fill(
                    cat,
                    width=27
                )

                category_line_counts.append(
                    max(1, wrapped_category.count("\n") + 1)
                )

                row = [wrapped_category]

                for assessment in selected_assessments:

                    row.append(
                        f"{assessment['categories'][cat]:.3f}"
                    )

                table_data.append(row)

            # Total score row
            total_row = ["Total score"]

            for assessment in selected_assessments:

                total_row.append(
                    f"{assessment['score']:.3f}"
                )

            table_data.append(total_row)

            # --------------------------------------
            # COLUMN WIDTHS
            # --------------------------------------

            first_col_width = 0.40

            other_col_width = (
                0.60 / len(selected_assessments)
            )

            column_widths = (
                [first_col_width]
                + [
                    other_col_width
                    for _ in selected_assessments
                ]
            )

            comparison_table = table_ax.table(
                cellText=table_data,
                colLabels=column_labels,
                cellLoc="center",
                colLoc="center",
                colWidths=column_widths,
                loc="center"
            )

            comparison_table.auto_set_font_size(False)

            # --------------------------------------
            # TABLE FONT SIZE
            # --------------------------------------

            if n_categories <= 8:

                table_font_size = (
                    8.5 if len(selected_assessments) <= 3
                    else 7.5
                )

            elif n_categories <= 12:

                table_font_size = (
                    7.5 if len(selected_assessments) <= 3
                    else 7
                )

            else:

                table_font_size = 6.5

            comparison_table.set_fontsize(
                table_font_size
            )

            # --------------------------------------
            # DYNAMIC ROW HEIGHTS
            # --------------------------------------

            header_line_count = max(
                1,
                max(
                    label.count("\n") + 1
                    for label in column_labels
                )
            )

            # Give more height to rows containing wrapped text
            row_height_weights = [
                max(1.4, header_line_count * 1.15)
            ]

            for line_count in category_line_counts:

                row_height_weights.append(
                    max(1.0, line_count * 1.15)
                )

            # Total score row
            row_height_weights.append(1.2)

            # Keep the entire table within the available area
            total_height_units = sum(row_height_weights)

            target_table_height = 0.90

            row_heights = [
                target_table_height
                * weight
                / total_height_units
                for weight in row_height_weights
            ]

            for row_index, row_height in enumerate(row_heights):

                for col_index in range(
                    len(column_labels)
                ):

                    cell = comparison_table[
                        (row_index, col_index)
                    ]

                    cell.set_height(row_height)

            # --------------------------------------
            # TABLE FORMATTING
            # --------------------------------------

            for (row, col), cell in comparison_table.get_celld().items():

                cell.set_edgecolor("#D0D0D0")
                cell.set_linewidth(0.6)

                cell.get_text().set_wrap(True)
                cell.get_text().set_verticalalignment("center")

                # Header row
                if row == 0:

                    cell.set_facecolor(PRIMARY_COLOR)

                    cell.get_text().set_color("white")

                    cell.get_text().set_fontweight("bold")

                # Total score row
                elif row == n_categories + 1:

                    cell.set_facecolor("#E8EEF6")

                    cell.get_text().set_fontweight("bold")

                    cell.set_linewidth(0.9)

                else:

                    cell.set_facecolor("white")

            # --------------------------------------
            # FOOTER
            # --------------------------------------

            fig_print.text(
                0.5,
                0.045,
                "POL²ES – Preliminary assessment of extraction "
                "systems at laboratory scale",
                ha="center",
                va="center",
                fontsize=8,
                color="#777777"
            )

            # --------------------------------------
            # EXPORT PNG
            # --------------------------------------

            comparison_buffer = io.BytesIO()

            fig_print.savefig(
                comparison_buffer,
                format="png",
                dpi=300,
                facecolor="white"
            )

            comparison_buffer.seek(0)

            st.download_button(
                label="Download comparison (PNG)",
                data=comparison_buffer.getvalue(),
                file_name="POL2ES_assessment_comparison.png",
                mime="image/png",
                key="download_comparison_png"
            )

            plt.close(fig_print)

    else:

        st.info(
            "Select at least two assessments to start the comparison."
        )
