import pandas as pd
import re
from .comment_extractor import extract_comment


def find_header_index(df_raw) -> int:
    for idx, row in df_raw.iterrows():
        row_str = " ".join([str(val).strip() for val in row.values if pd.notnull(val)])
        if "Part" in row_str and "Status" in row_str and "Review Comment" in row_str:
            return idx
    return 0


def clean_part_name(raw_part):
    if pd.isna(raw_part) or not str(raw_part).strip():
        return None
    match = re.search(r"^([A-Z0-9\.]+)", str(raw_part).strip())
    if match and "." in match.group(1):
        return match.group(1)
    return None


def process_file(file_path: str, target_heading: str):
    sheet_name = "Review Comments"

    try:
        df_raw = pd.read_excel(
            file_path, sheet_name=sheet_name, header=None, engine="openpyxl"
        )
    except Exception as e:
        return "", []

    gen_obs = ""
    for idx, row in df_raw.iterrows():
        row_strs = [str(x).strip() for x in row.values if pd.notna(x)]
        if any("General Project Observations:" in str(x) for x in row_strs):
            if idx + 1 < len(df_raw):
                next_row = df_raw.iloc[idx + 1]
                obs_vals = [
                    str(x).strip()
                    for x in next_row.values
                    if pd.notna(x) and str(x).strip() != ""
                ]
                if obs_vals:
                    gen_obs = obs_vals[0]
            break

    header_idx = find_header_index(df_raw)
    df = pd.read_excel(
        file_path, sheet_name=sheet_name, header=header_idx, engine="openpyxl"
    )
    df.columns = [str(col).strip() for col in df.columns]

    points_col = next((c for c in df.columns if "Point" in c), None)

    df["Clean_Part"] = df["Part"].apply(clean_part_name)
    df["Clean_Part"] = df["Clean_Part"].ffill()

    df = df.dropna(subset=["Clean_Part"])
    results = []

    for part_id, group_df in df.groupby("Clean_Part", sort=False):
        # Deduplication: Calculate a completeness score to prioritize the row with filled data
        group_df = group_df.copy()
        group_df["score"] = (
            group_df["Status"].notna().astype(int)
            + (group_df[points_col].notna().astype(int) if points_col else 0)
            + group_df["Review Comment"].notna().astype(int)
        )

        best_row = group_df.sort_values("score", ascending=False).iloc[0]

        raw_comments_list = [
            str(x)
            for x in group_df["Review Comment"]
            if pd.notna(x) and str(x).strip() != "nan"
        ]
        combined_comment = "\n".join(raw_comments_list).strip()

        extracted_comment = extract_comment(combined_comment, target_heading)

        # Status parsing: Assign null if blank
        status_val = best_row["Status"]
        status = (
            str(status_val).strip()
            if pd.notna(status_val) and str(status_val).strip() != "nan"
            else None
        )

        # Points parsing: Retain floats, default blanks to 0
        raw_points = (
            str(best_row[points_col]).strip()
            if points_col and pd.notna(best_row[points_col])
            else ""
        )
        if not raw_points or raw_points == "nan":
            points = 0
        else:
            try:
                points = float(raw_points)
                if points.is_integer():
                    points = int(points)
            except ValueError:
                points = 0

        base_data = {
            "part_id": part_id,
            "points": points,
            "status": status,
            "review_comment": extracted_comment if extracted_comment else "",
        }

        results.append(base_data)

    return gen_obs, results
