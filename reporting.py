"""Export the complete project report as a ZIP package."""
import os # التعامل مع الملفات والمجلدات والمسارات
import zipfile # إنشاء ملفات ZIP وضغط الملفات بداخلها
import gradio as gr
import pandas as pd
import matplotlib.pyplot as plt # رسم الرسوم البيانية وحفظها كصور

from data_cleaning import prepare_cleaned_data, save_cleaned_dataset
from raid_calculations import (
    usable_capacity_gb, transfer_time_ms, rotational_latency_ms,
    service_time_ms, write_penalty
)
from raid_simulation import run_raid_simulation, recovery_runs
            #إنشاء التقرير الكامل 
def export_full_report(file_path, output_folder, num_disks, disk_size_gb,
                       transfer_rate_MBps, seek_ms, rpm):
    if file_path is None:
        raise gr.Error("Upload a CSV or TXT file first.")
    if not output_folder or not output_folder.strip():   # لو المسار فاضي او فيه مسافات بس
        raise gr.Error("Enter a destination folder path.")
    if num_disks is None or int(num_disks) != num_disks or num_disks < 4:
        raise gr.Error("Number of disks must be a whole number of at least 4.")
    if disk_size_gb is None or disk_size_gb <= 0:
        raise gr.Error("Disk size must be greater than zero.")
    if transfer_rate_MBps is None or transfer_rate_MBps <= 0:
        raise gr.Error("Transfer rate must be greater than zero.")
    if seek_ms is None or seek_ms < 0 or rpm is None or rpm <= 0:
        raise gr.Error("Enter valid seek time and RPM values.")

    output_folder = os.path.abspath(os.path.expanduser(output_folder.strip()))
    # شيل المسافات وحول علامة التلدا الي مسار كامل وتحويل المسار الي ابسليوت باث 
    os.makedirs(output_folder, exist_ok=True)  # انشاء الفولدر لو مش موجود

    cleaned_df, before_rows, after_missing, duplicate_count = prepare_cleaned_data(file_path)
    simulation_df, simulation_message = run_raid_simulation(file_path, num_disks=int(num_disks), disk_size_gb=float(disk_size_gb))
    recovery_df = recovery_runs.copy()
    extension = os.path.splitext(file_path)[1].lower()
            #    بتفصل اسم الملف عن الامتداد و نخلي الامتداد حروف صغيره 
            # vvv.csv -> ["vvv", ".csv"] 
    cleaned_name = "cleaned_dataset" + extension
    cleaned_path = os.path.join(output_folder, cleaned_name)
    save_cleaned_dataset(cleaned_df, cleaned_path, extension)

    original_size = os.path.getsize(file_path)
    cleaned_size = os.path.getsize(cleaned_path)
    size_saved = original_size - cleaned_size
    size_saved_pct = (size_saved / original_size * 100) if original_size else 0
    size_ratio = (original_size / cleaned_size) if cleaned_size else 0

    raw_capacity = int(num_disks) * disk_size_gb
    raids = ["RAID 0", "RAID 5", "RAID 6"]
    usable = [
        usable_capacity_gb(int(num_disks), disk_size_gb, raid_level)
        for raid_level in raids
    ]
    
    redundancy = [raw_capacity - value for value in usable]
    capacity_df = pd.DataFrame({
        "RAID": raids,
        "Raw Capacity (GB)": [raw_capacity] * 3,
        "Usable Capacity (GB)": usable,
        "Redundancy Capacity (GB)": redundancy,
        "Redundancy (%)": [round(v / raw_capacity * 100, 2) for v in redundancy],
    })

    transfer_ms = transfer_time_ms(cleaned_size, transfer_rate_MBps)
    latency_ms = rotational_latency_ms(rpm)
    service_ms = service_time_ms(
        seek_ms, rpm, cleaned_size, transfer_rate_MBps
    )
    penalties = [write_penalty(raid_level) for raid_level in raids]
    storage_time_df = pd.DataFrame({
        "RAID": raids,
        "Base Service Time (ms)": [round(service_ms, 6)] * 3,
        "Write Penalty": penalties,
        "Estimated Storage Time (ms)": [round(service_ms * p, 6) for p in penalties],
    })

    size_df = pd.DataFrame({
        "Metric": ["Original size (Bytes)", "Cleaned size (Bytes)",
                   "Size difference (Bytes)", "Space saved (%)",
                   "Original / cleaned size ratio", "Rows before cleaning",
                   "Rows after missing-value removal", "Duplicates detected",
                   "Rows/lines after cleaning"],
        "Value": [original_size, cleaned_size, size_saved,
                  round(size_saved_pct, 2), round(size_ratio, 4), before_rows,
                  after_missing, duplicate_count, len(cleaned_df)],
    })

    capacity_csv = os.path.join(output_folder, "raid_capacity_report.csv")
    size_csv = os.path.join(output_folder, "file_size_report.csv")
    time_csv = os.path.join(output_folder, "raid_storage_time_report.csv")
    simulation_csv = os.path.join(output_folder, "raid_simulation_report.csv")
    recovery_csv = os.path.join(output_folder, "raid_recovery_report.csv")
    capacity_df.to_csv(capacity_csv, index=False)
    size_df.to_csv(size_csv, index=False)
    storage_time_df.to_csv(time_csv, index=False)
    simulation_df.to_csv(simulation_csv, index=False)
    recovery_df.to_csv(recovery_csv, index=False)

    size_fig, size_ax = plt.subplots()
    size_ax.bar(["Original", "Cleaned"], [original_size, cleaned_size])
    size_ax.set_title("File Size Before and After Cleaning")
    size_ax.set_ylabel("Bytes")
    plt.tight_layout() #ضبط المسافات داخل الرسم
    size_png = os.path.join(output_folder, "file_size_comparison.png")
    size_fig.savefig(size_png)
    plt.close(size_fig)

    capacity_fig, capacity_ax = plt.subplots()
    capacity_ax.bar(raids, usable)
    capacity_ax.set_title("RAID Usable Capacity Comparison")
    capacity_ax.set_ylabel("GB")
    plt.tight_layout() #ضبط المسافات داخل الرسم
    capacity_png = os.path.join(output_folder, "raid_capacity_comparison.png")
    capacity_fig.savefig(capacity_png)
    plt.close(capacity_fig)

    recovery_png = os.path.join(output_folder, "raid_recovery_time.png")
    recovery_fig, recovery_ax = plt.subplots()
    if not recovery_df.empty:
        recovery_ax.plot(recovery_df["FileSize_Bytes"], recovery_df["RecoveryTime_s"], marker="o") 
        # لإنشاء Line Chart                 x                               y             دايره 
    else:
        recovery_ax.text(0.5, 0.5, "No recovery tests recorded", ha="center", va="center")

    recovery_ax.set_title("RAID 5 Recovery Time vs File Size")
    recovery_ax.set_xlabel("File Size (Bytes)")
    recovery_ax.set_ylabel("Recovery Time (seconds)")
    recovery_ax.grid(True)
    plt.tight_layout() #ضبط المسافات داخل الرسم
    recovery_fig.savefig(recovery_png)
    plt.close(recovery_fig)

    source_name = os.path.basename(file_path) # اسم الملف منغير المسار كامل 
    summary_path = os.path.join(output_folder, "Storage_Report.txt")
    with open(summary_path, "w", encoding="utf-8") as report:
        report.write("DATA CLEANING & RAID STORAGE EFFICIENCY REPORT\n")
        report.write("=" * 48 + "\n")
        report.write("Source file: " + source_name + "\n")
        report.write("Rows before cleaning: " + str(before_rows) + "\n")
        report.write("Rows after removing missing values: " + str(after_missing) + "\n")
        report.write("Duplicate rows detected and removed: " + str(duplicate_count) + "\n")
        report.write("Rows/lines after cleaning: " + str(len(cleaned_df)) + "\n")
        report.write("Original size (Bytes): " + str(original_size) + "\n")
        report.write("Cleaned size (Bytes): " + str(cleaned_size) + "\n")
        report.write("Size difference (Bytes): " + str(size_saved) + "\n")
        report.write("Space saved (%): " + str(round(size_saved_pct, 2)) + "\n")
        report.write("Original / cleaned size ratio: " + str(round(size_ratio, 4)) + "\n")
        report.write("\nNOTE: Space saved is the file-size reduction after cleaning. The ratio is original size / cleaned size; this is not a compression algorithm.\n")
        report.write("\nRAID CAPACITY\n")
        report.write(capacity_df.to_string(index=False) + "\n")
        report.write("\nRAID SIMULATION RESULTS\n")
        report.write(simulation_df.to_string(index=False) + "\n")
        report.write(simulation_message + "\n")
        report.write("\nRAID 5 RECOVERY HISTORY\n")
        report.write(recovery_df.to_string(index=False) if not recovery_df.empty else "No recovery runs recorded.")
        report.write("\n\nESTIMATED STORAGE TIME\n")
        report.write("Transfer time (ms): " + str(round(transfer_ms, 6)) + "\n")
        report.write("Average rotational latency (ms): " + str(round(latency_ms, 6)) + "\n")
        report.write("Seek time (ms): " + str(seek_ms) + "\n")
        report.write("Base service time (ms): " + str(round(service_ms, 6)) + "\n")
        report.write(storage_time_df.to_string(index=False) + "\n")
        report.write("\nStorage-time values are theoretical estimates based on Lab 3 service time and Lab 5 write penalties.\n")
        report.write("RAID 5 uses XOR parity and the recovery test verifies rebuilt disk records.\n")
        report.write("RAID 6 simulation uses P/Q dual parity: P is XOR and Q uses GF(2^8) arithmetic. The helper function can rebuild up to two missing shards in a stripe.\n")

    zip_path = os.path.join(output_folder, "Idea4_Storage_Report.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in [
            cleaned_name, "raid_capacity_report.csv", "file_size_report.csv",
            "raid_storage_time_report.csv", "raid_simulation_report.csv", "raid_recovery_report.csv", "Storage_Report.txt",
            "file_size_comparison.png", "raid_capacity_comparison.png", "raid_recovery_time.png"
        ]:
            archive.write(os.path.join(output_folder, name), arcname=name)

    return zip_path, (
        "Report exported successfully to:\n" + output_folder +
        "\n\nIncluded: cleaned dataset, CSV reports (including RAID 5 recovery history), TXT summary, and 3 PNG charts."
    )
