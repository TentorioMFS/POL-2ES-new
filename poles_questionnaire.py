
"""Questionnaire loading and structure validation for POLES."""

def load_categories(data, selected_phase="Organic phase"):
    """
    Load and validate the categories for the selected phase.
    Supports the current entry_branch structure and legacy formats.
    """
    if not isinstance(data, dict):
        raise ValueError("The questionnaire JSON root must be an object.")

    if "entry_branch" in data:
        entry_branch = data["entry_branch"]

        if not isinstance(entry_branch, dict):
            raise ValueError("Invalid entry_branch configuration.")

        branches = entry_branch.get("branches", {})
        selected_branch = branches.get(selected_phase)

        if not isinstance(selected_branch, dict):
            raise ValueError(
                f'The selected branch "{selected_phase}" was not found.'
            )

        categories = selected_branch.get("categories")

    elif isinstance(data.get("categories"), dict):
        categories = data["categories"]

    elif isinstance(data.get(selected_phase), dict):
        branch = data[selected_phase]
        categories = branch.get("categories", branch)

    elif isinstance(data.get("Organic phase"), dict):
        categories = data["Organic phase"]

    else:
        categories = data

    if not isinstance(categories, dict):
        raise ValueError(
            f'No valid categories found for "{selected_phase}".'
        )

    if not categories:
        raise ValueError(
            f'The questionnaire for "{selected_phase}" is not yet configured.'
        )

    validated = {}

    for category_name, category_content in categories.items():
        if isinstance(category_content, list):
            validated[category_name] = list(category_content)

        elif (
            isinstance(category_content, dict)
            and category_content.get("type") == "category_gate"
        ):
            validated[category_name] = dict(category_content)

        else:
            raise ValueError(
                f"Invalid configuration for category '{category_name}'. "
                "Expected a list of questions or a category_gate object."
            )

    return validated


def load_organic_categories(data):
    """Backward-compatible loader for the organic phase."""
    return load_categories(data, "Organic phase")


