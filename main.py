import os
import json
import zipfile
import re
from utils.excel_parser import process_file


def build_db_mapping_from_sql(sql_file_path: str):
    """
    Parses the raw SQL dump to automatically map project numbers and phases to their review IDs.
    Returns a dictionary structured like: {project_number: [{'review_id': 123, 'phase': 'final performance'}, ...]}
    """
    if not os.path.exists(sql_file_path):
        print(f"Warning: SQL file '{sql_file_path}' not found. IDs will be null.")
        return {}

    project_map = {}  # Maps internal project_id -> project_number
    review_map = {}  # Maps project_number -> list of reviews

    with open(sql_file_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    # 1. Extract projects: Looks for (id, 'project_number', ...)
    project_pattern = re.compile(r"\((\d+),\s*'(\d{8,12})'")
    for match in project_pattern.finditer(content):
        p_id = int(match.group(1))
        p_number = int(match.group(2))
        project_map[p_id] = p_number

    # 2. Extract reviews: Looks for (id, project_id, 'phase')
    review_pattern = re.compile(r"\((\d+),\s*(\d+),\s*'([^']+)'")
    for match in review_pattern.finditer(content):
        r_id = int(match.group(1))
        p_id = int(match.group(2))
        phase = match.group(3).lower()

        if p_id in project_map:
            p_number = project_map[p_id]
            if p_number not in review_map:
                review_map[p_number] = []
            review_map[p_number].append({"review_id": r_id, "phase": phase})

    return review_map


def get_automated_review_id(review_map: dict, project_number: int, filename: str):
    """Determines the correct DB review ID by matching the filename to the DB phase."""
    if not project_number or project_number not in review_map:
        return None

    name_lower = filename.lower()
    target_phase = ""

    # Determine the target phase string based on the filename
    if "prelim" in name_lower and "perf" in name_lower:
        target_phase = "preliminary performance"
    elif "final" in name_lower and "perf" in name_lower:
        target_phase = "final performance"
    elif "prelim" in name_lower and "doc" in name_lower:
        target_phase = "preliminary documentation"
    elif "final" in name_lower and "doc" in name_lower:
        target_phase = "final documentation"
    elif "final" in name_lower and "precert" in name_lower:
        target_phase = "final precertification"
    elif "prelim" in name_lower and "precert" in name_lower:
        target_phase = "preliminary precertification"

    # Search the mapped reviews for a matching phase
    for rev in review_map[project_number]:
        # 'pv' is sometimes used as a shorthand for Preliminary Performance in the DB
        if target_phase in rev["phase"] or (
            target_phase == "preliminary performance" and rev["phase"] == "pv"
        ):
            return rev["review_id"]

    return None


def get_target_heading(filename: str) -> str:
    """Dynamically sets the target extraction heading based on the report filename."""
    name_lower = filename.lower()
    if "prelim" in name_lower and "perf" in name_lower:
        return "PRELIMINARY PERFORMANCE REVIEW:"
    elif "final" in name_lower and "perf" in name_lower:
        return "FINAL PERFORMANCE REVIEW:"
    elif "prelim" in name_lower and "doc" in name_lower:
        return "PRELIMINARY DOCUMENTATION REVIEW:"
    elif "final" in name_lower and "doc" in name_lower:
        return "FINAL DOCUMENTATION REVIEW:"
    elif "final" in name_lower and "precert" in name_lower:
        return "FINAL PRECERTIFICATION REVIEW:"
    elif "prelim" in name_lower and "precert" in name_lower:
        return "PRELIMINARY PRECERTIFICATION REVIEW:"
    return "FINAL PERFORMANCE REVIEW:"


def main():
    input_dir = "input_excels"
    output_dir = "output_json"
    combined_dir = "output_combined"
    zip_dir = "output_zip"
    sql_file = "all_tables.sql"  # Your database dump file

    os.makedirs(input_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(combined_dir, exist_ok=True)
    os.makedirs(zip_dir, exist_ok=True)

    # Automatically parse the SQL dump to create our lookup map
    print(f"Parsing '{sql_file}' for database IDs...")
    db_review_map = build_db_mapping_from_sql(sql_file)

    all_files = os.listdir(input_dir)
    combined_data = {}
    processed_count = 0

    for filename in all_files:
        if filename.endswith(".xlsx") and not filename.startswith("~"):
            file_path = os.path.join(input_dir, filename)

            target_heading = get_target_heading(filename)
            gen_obs, extracted_data = process_file(file_path, target_heading)

            if extracted_data:
                base_name = os.path.splitext(filename)[0]

                id_match = re.search(r"^(\d+)", filename)
                project_number = int(id_match.group(1)) if id_match else None

                # Dynamically fetch the actual database ID using our new automated function
                db_id = get_automated_review_id(db_review_map, project_number, filename)

                structured_payload = {
                    "project_review": {
                        "id": db_id,
                        "project_number": project_number,
                        "general_observation": gen_obs,
                    },
                    "responses": extracted_data,
                }

                output_path = os.path.join(output_dir, f"{base_name}.json")

                with open(output_path, "w", encoding="utf-8") as out_file:
                    json.dump(
                        structured_payload, out_file, indent=4, ensure_ascii=False
                    )

                combined_data[base_name] = structured_payload
                processed_count += 1

    if processed_count > 0:
        combined_file_path = os.path.join(combined_dir, "combined_reviews.json")
        with open(combined_file_path, "w", encoding="utf-8") as combined_out:
            json.dump(combined_data, combined_out, indent=4, ensure_ascii=False)

        zip_file_path = os.path.join(zip_dir, "all_results.zip")
        with zipfile.ZipFile(zip_file_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for filename in os.listdir(output_dir):
                if filename.endswith(".json"):
                    file_to_zip = os.path.join(output_dir, filename)
                    zipf.write(file_to_zip, arcname=f"individual_jsons/{filename}")
            zipf.write(combined_file_path, arcname="combined_reviews.json")

    print(f"Success! Processed {processed_count} files.")


if __name__ == "__main__":
    main()
