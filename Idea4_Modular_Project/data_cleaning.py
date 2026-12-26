"""CSV/TXT loading, inspection and cleaning functions."""
import os
import tempfile
import pandas as pd
import matplotlib.pyplot as plt

def strip_text_columns(df):
    """Remove surrounding spaces and convert empty text fields to missing values."""
    text_columns = df.select_dtypes(include=["object"]).columns
    for column in text_columns:
        df[column] = df[column].str.strip()
        df[column] = df[column].replace("", pd.NA)
    return df

def save_cleaned_dataset(cleaned_df, output_path, extension):
    """Save the cleaned data in the same format as the uploaded file."""
    if extension == ".csv":
        cleaned_df.to_csv(output_path, index=False)
    elif extension == ".txt":
        with open(output_path, "w", encoding="utf-8") as file:
            for line in cleaned_df["Text"].tolist():
                file.write(str(line) + "\n")
    else:
        raise ValueError("Unsupported file type. Please upload CSV or TXT.")
    return output_path

def prepare_cleaned_data(file_path):
    """Load CSV/TXT and apply the same cleaning steps everywhere (Lab 2)."""
    if file_path is None:
        raise ValueError("Please upload a CSV or TXT file first.")

    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".csv":
        original_df = pd.read_csv(file_path)
        before_rows = len(original_df)
        cleaned_df = strip_text_columns(original_df.copy())
        no_missing_df = cleaned_df.dropna()
        duplicate_count = int(no_missing_df.duplicated().sum())
        cleaned_df = no_missing_df.drop_duplicates()
        return cleaned_df, before_rows, len(no_missing_df), duplicate_count

    if extension == ".txt":
        with open(file_path, "r", encoding="utf-8") as file:
            lines = file.readlines()
        text_df = strip_text_columns(pd.DataFrame({"Text": lines}))
        text_df = text_df.dropna(subset=["Text"])
        after_missing = len(text_df)
        duplicate_count = int(text_df.duplicated().sum())
        cleaned_df = text_df.drop_duplicates()
        return cleaned_df, len(lines), after_missing, duplicate_count

    raise ValueError("Unsupported file type. Please upload CSV or TXT.")

def load_and_clean(file_path):
    if file_path is None:
        return None, "Please upload a CSV or TXT file."
    try:
        cleaned_df, before_rows, after_missing, duplicate_count = prepare_cleaned_data(file_path)
        extension = os.path.splitext(file_path)[1].lower()
        file_size = os.path.getsize(file_path)
        label = "Rows" if extension == ".csv" else "Lines"
        message = (
            extension[1:].upper() + " loaded successfully.\n"
            + "File size (Bytes): " + str(file_size) + "\n"
            + label + " before cleaning: " + str(before_rows) + "\n"
            + label + " after removing missing values: " + str(after_missing) + "\n"
            + "Missing values removed: " + str(before_rows - after_missing) + "\n"
            + "Duplicate rows/lines detected and removed: " + str(duplicate_count) + "\n"
            + label + " after cleaning: " + str(len(cleaned_df))
        )
        return cleaned_df, message
    except Exception as error:
        return None, "Could not clean the file: " + str(error)

def compare_storage_size(file_path):
    if file_path is None:
        return None, None, "Please upload a CSV or TXT file first."

    cleaned_df, before_rows, after_missing, duplicates = prepare_cleaned_data(file_path)
    extension = os.path.splitext(file_path)[1].lower()
    original_size = os.path.getsize(file_path)

    with tempfile.TemporaryDirectory() as temp_dir:
        cleaned_path = os.path.join(temp_dir, "cleaned_dataset" + extension)
        save_cleaned_dataset(cleaned_df, cleaned_path, extension)
        processed_size = os.path.getsize(cleaned_path)

    size_difference = original_size - processed_size
    reduction_percentage = (size_difference / original_size * 100) if original_size else 0
    size_ratio = (original_size / processed_size) if processed_size else 0
    rows_after_cleaning = len(cleaned_df)

    result_df = pd.DataFrame({
        "Metric": [
            "Original file size (Bytes)",
            "Cleaned file size (Bytes)",
            "Size difference (Bytes)",
            "Space saved (%)",
            "Original / cleaned size ratio",
            "Rows before cleaning",
            "Rows after removing missing values",
            "Duplicate rows/lines detected",
            "Rows/lines after cleaning",
        ],
        "Value": [
            original_size, processed_size, size_difference,
            round(reduction_percentage, 2), round(size_ratio, 4),
            before_rows, after_missing, duplicates, rows_after_cleaning,
        ],
    })

    fig, ax = plt.subplots()
    ax.bar(["Original", "Cleaned"], [original_size, processed_size])
    ax.set_title("File Size Before and After Cleaning")
    ax.set_ylabel("Size (Bytes)")
    plt.tight_layout()

    note = (
        "The original and cleaned files are compared using the same format. "
        "The size ratio is a before/after size comparison, not a compression algorithm. "
        "A negative space-saved value means the cleaned output became larger."
    )
    return result_df, fig, note
