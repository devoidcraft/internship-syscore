import os
import json
import zipfile
import re
from utils.excel_parser import process_file

# --- DATABASE ID MAPPING ---
# ACTION REQUIRED: You must populate this dictionary using "Option A (Nova UI)"
# or "Option B (SQL)" to get the true `project_reviews.id`.
PROJECT_DB_ID_MAPPING = {
    # Replace these dummy IDs (12345) with the real database IDs you look up:
    2202025160: 12345,  # Pohlad
    2202025367: 12345,  # Shenzhen
    2202025410: 12345,  # Accenture
    2202025417: 12345,  # U-Center
    2202025447: 12345,  # St Michel
}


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

    os.makedirs(input_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(combined_dir, exist_ok=True)
    os.makedirs(zip_dir, exist_ok=True)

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

                # Fetch the actual database ID from the mapping dictionary at the top
                db_id = PROJECT_DB_ID_MAPPING.get(project_number, None)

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


if __name__ == "__main__":
    main()
