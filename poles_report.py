"""PDF report generation for POLES."""
import io
import os
import html
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether
)
from reportlab.lib import colors as pdfcolors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import cm
from reportlab.lib.pagesizes import A4
from PIL import Image as PILImage, ImageDraw, ImageFont
from poles_scoring import category_label


def render_pdf_export(st, assessment_name, final, category_results, question_details, fig, img_buffer, primary_color, mandatory_threshold, app_dir):
    """Build the PDF and expose Streamlit's download button."""
    header_path = os.path.join(app_dir, "POL2ESlogonew.png")
    pdf_buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        topMargin=1 * cm
    )

    styles = getSampleStyleSheet()

    elements = []


    # ----------------------------------
    # PDF TITLE STYLES
    # ----------------------------------

    title_style = ParagraphStyle(
        name="POLES_Title",
        fontName="Helvetica-Bold",
        fontSize=32,
        leading=28,
        textColor=pdfcolors.HexColor(primary_color),
        alignment=TA_CENTER
    )

    subtitle_style = ParagraphStyle(
        name="POLES_Subtitle",
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=24,
        textColor=pdfcolors.HexColor(primary_color),
        alignment=TA_CENTER,
        spaceAfter=10
    )


    
    # ----------------------------------
    # PDF HEADER
    # ----------------------------------

    header_img = Image(header_path)

    # Larghezza massima e altezza proporzionale
    max_width = 13 * cm
    max_height = 4 * cm

    scale = min(
        max_width / header_img.imageWidth,
        max_height / header_img.imageHeight
    )

    header_img.drawWidth = header_img.imageWidth * scale
    header_img.drawHeight = header_img.imageHeight * scale
    header_img.hAlign = "CENTER"

    elements.append(header_img)
    elements.append(Spacer(1, 0.25 * cm))



    # ----------------------------------
    # PDF SUBTITLE AND FINAL SCORE
    # ----------------------------------

    elements.append(
        Paragraph(
            html.escape(assessment_name),
            subtitle_style
        )
    )

    elements.append(Spacer(1, 0.3 * cm))

    elements.append(
        Paragraph(
            f"Final score: {final:.3f}",
            styles["BodyText"]
        )
    )

    elements.append(Spacer(1, 0.3 * cm))


    # ----------------------------------
    # PDF PASS / FAIL
    # ----------------------------------
    active_categories = {
        cat: data for cat, data in category_results.items()
        if data.get("weight", 0) > 0
    }
    mandatory_failures = [
        cat for cat, data in active_categories.items()
        if data["score"] < mandatory_threshold
    ]
    passed = len(mandatory_failures) == 0
    if passed:

        elements.append(
            Paragraph(
                f"PASS - all active categories ≥ {mandatory_threshold}",
                styles["BodyText"]
            )
        )

    else:

        elements.append(
            Paragraph(
                f"FAIL - categories below {mandatory_threshold}:",
                styles["BodyText"]
            )
        )

        for cat in mandatory_failures:

            elements.append(
                Paragraph(
                    f"• {html.escape(str(cat))}",
                    styles["BodyText"]
                )
            )

    elements.append(Spacer(1, 0.5 * cm))


    # ----------------------------------
    # PDF CATEGORY TABLE
    # ----------------------------------

    table_data = [[
        "Category",
        "Score",
        "Weight",
        "Evaluation"
    ]]

    for cat, data in category_results.items():

        cat_score = data["score"]
        label = category_label(cat_score)

        table_data.append([
            Paragraph(html.escape(str(cat)), styles["BodyText"]),
            f"{cat_score:.3f}",
            f'{data["weight"]:.2f}%',
            label
        ])

    table = Table(
        table_data,
        colWidths=[
            6 * cm,
            3 * cm,
            2.5 * cm,
            4 * cm
        ],
        repeatRows=1
    )

    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, pdfcolors.black),
        ("BACKGROUND", (0, 0), (-1, 0), pdfcolors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP")
    ]))

    elements.append(table)


    # ----------------------------------
    # PDF QUESTIONS TABLE
    # ----------------------------------

    elements.append(Spacer(1, 0.5 * cm))

    elements.append(
        Paragraph(
            "Questions and Answers",
            styles["Heading2"]
        )
    )

    questions_data = [[
        "Category",
        "Question",
        "Answer",
        "Score",
        "Weight"
    ]]

    for item in question_details:

        if category_results[item["category"]]["weight"] == 0:
            continue

        questions_data.append([
            Paragraph(
                html.escape(str(item["category"])),
                styles["BodyText"]
            ),
            Paragraph(
                html.escape(str(item["question"])),
                styles["BodyText"]
            ),
            Paragraph(
                html.escape(str(item["answer"])),
                styles["BodyText"]
            ),
            f"{item['score']:.3f}",
            str(item["weight"])
        ])

    questions_table = Table(
        questions_data,
        colWidths=[
            3 * cm,
            7.5 * cm,
            4 * cm,
            2 * cm,
            1.5 * cm
        ],
        repeatRows=1
    )

    questions_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, pdfcolors.black),
        ("BACKGROUND", (0, 0), (-1, 0), pdfcolors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 6),
        ("LEADING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    elements.append(questions_table)
    elements.append(Spacer(1, 0.7 * cm))


    # ----------------------------------
    # PDF GRAPH
    # ----------------------------------

    try:

        img_buffer.seek(0)

        graph_image = Image(img_buffer)

        graph_image.drawWidth = 17 * cm
        graph_image.drawHeight = 17 * cm

        elements.append(
            KeepTogether([graph_image])
        )

    except Exception:

        elements.append(
            Paragraph(
                "Graph not available",
                styles["BodyText"]
            )
        )


    # ----------------------------------
    # BUILD PDF
    # ----------------------------------

    doc.build(elements)

    pdf_buffer.seek(0)

    safe_filename = "".join(
        c if c.isalnum() or c in ("-", "_") else "_"
        for c in assessment_name
    ).strip("_")

    if not safe_filename:
        safe_filename = "POLES_assessment"

    st.download_button(
        label="Download PDF report",
        data=pdf_buffer,
        file_name=f"{safe_filename}.pdf",
        mime="application/pdf"
    )


