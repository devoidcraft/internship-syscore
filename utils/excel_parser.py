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
        matching_rows = []

        # 1. Check each sub-row individually for a matching phase comment
        for idx, row in group_df.iterrows():
            raw_comment = str(row.get("Review Comment", ""))
            if pd.isna(row.get("Review Comment")) or raw_comment.strip() == "nan":
                raw_comment = ""

            extracted = extract_comment(raw_comment, target_heading)
            if extracted:
                matching_rows.append((row, extracted))

        # 2. If matching sub-rows are found, pick the single BEST sub-row to avoid mixing data
        if matching_rows:
            best_match = None
            max_score = -1.0

            for r, ext_comm in matching_rows:
                raw_points = (
                    str(r.get(points_col, "")).strip()
                    if points_col and pd.notna(r.get(points_col))
                    else ""
                )
                try:
                    pts = float(raw_points)
                except ValueError:
                    pts = 0.0

                status_val = r.get("Status", "")
                has_status = (
                    1
                    if pd.notna(status_val)
                    and str(status_val).strip() not in ("nan", "")
                    else 0
                )

                # Weight points highly, but also give credit for having a status
                score = (pts * 10) + has_status

                if score > max_score:
                    max_score = score
                    status_str = str(status_val).strip() if has_status else None
                    final_pts = int(pts) if pts.is_integer() else pts

                    best_match = {
                        "part_id": part_id,
                        "points": final_pts,
                        "status": status_str,
                        "review_comment": ext_comm,
                    }

            if best_match:
                results.append(best_match)

        # 3. Fallback for parts with no matching comments (e.g., Not Attempted, Withdrawn entirely)
        else:
            group_df = group_df.copy()
            group_df["score"] = group_df["Status"].notna().astype(int) + (
                group_df[points_col].notna().astype(int) if points_col else 0
            )

            best_row = group_df.sort_values("score", ascending=False).iloc[0]

            status_val = best_row.get("Status", "")
            status = (
                str(status_val).strip()
                if pd.notna(status_val) and str(status_val).strip() not in ("nan", "")
                else None
            )

            raw_points = (
                str(best_row.get(points_col, "")).strip()
                if points_col and pd.notna(best_row.get(points_col))
                else ""
            )
            try:
                points = float(raw_points)
                if points.is_integer():
                    points = int(points)
            except ValueError:
                points = 0

            results.append({
                "part_id": part_id,
                "points": points,
                "status": status,
                "review_comment": "",
            })

    return gen_obs, results
