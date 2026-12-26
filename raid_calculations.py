"""RAID capacity, disk timing and workload calculations."""
import gradio as gr
import pandas as pd
import matplotlib.pyplot as plt

from data_cleaning import prepare_cleaned_data

def rotational_latency_ms(rpm):
    if rpm <= 0:
        raise ValueError("RPM must be greater than zero.")
    return 30000.0 / rpm

def transfer_time_ms(io_size_bytes, transfer_rate_MBps):
    if io_size_bytes <= 0 or transfer_rate_MBps <= 0:
        raise ValueError("I/O size and transfer rate must be greater than zero.")
    return (io_size_bytes / (1024 * 1024)) / transfer_rate_MBps * 1000.0

def service_time_ms(seek_ms, rpm, io_size_bytes, transfer_rate_MBps):
    if seek_ms < 0:
        raise ValueError("Seek time cannot be negative.")
    return (
        seek_ms
        + rotational_latency_ms(rpm)
        + transfer_time_ms(io_size_bytes, transfer_rate_MBps)
    )

def iops_from_service_time(service_time):
    return 1000.0 / service_time if service_time > 0 else 0.0

def write_penalty(raid_level):
    penalties = {
        "RAID 0": 1,
        "RAID 1": 2,
        "RAID 5": 4,
        "RAID 6": 6,
        "RAID 10": 2,
    }
    if raid_level not in penalties:
        raise ValueError("Unsupported RAID level.")
    return penalties[raid_level]

def disk_load(total_workload_iops, read_ratio, write_ratio, raid_level):
    if total_workload_iops < 0:
        raise ValueError("Workload IOPS cannot be negative.")
    if abs(read_ratio + write_ratio - 1.0) > 0.001: # نسبة القراءة والكتابة مجموعهم يساوي 1
        raise ValueError("Read and write ratios must add up to 1.")
    return total_workload_iops * (
        read_ratio + write_ratio * write_penalty(raid_level)
    )
# المساحه المتاحه
def usable_capacity_gb(num_disks, disk_size_gb, raid_level):
    if num_disks < 2 or disk_size_gb <= 0:
        raise ValueError("Use at least two disks and a positive disk size.")
    if raid_level == "RAID 0":
        factor = num_disks
    elif raid_level == "RAID 1":
        factor = 1
    elif raid_level == "RAID 5":
        if num_disks < 3:
            raise ValueError("RAID 5 requires at least 3 disks.")
        factor = num_disks - 1
    elif raid_level == "RAID 6":
        if num_disks < 4:
            raise ValueError("RAID 6 requires at least 4 disks.")
        factor = num_disks - 2
    elif raid_level == "RAID 10":
        if num_disks < 4 or num_disks % 2:
            raise ValueError("RAID 10 requires an even number of at least 4 disks.")
        factor = num_disks / 2
    else:
        raise ValueError("Unsupported RAID level.")
    return factor * disk_size_gb
# مقارنه بين كل ال raid 
def raid_load_comparison(total_iops, read_ratio, write_ratio):
    if abs((read_ratio + write_ratio) - 1) > 0.011:
        raise gr.Error("Read Ratio + Write Ratio must equal 1.00.")
    raid_levels = ["RAID 0", "RAID 1", "RAID 5", "RAID 6"]
    loads = [
        disk_load(total_iops, read_ratio, write_ratio, raid_level)
        for raid_level in raid_levels
    ]
    # بتحط الريدات كلها الي قارنتهن ف الفورلوب بببعض في الداتا فريم
    result_df = pd.DataFrame({"RAID": raid_levels, "Disk Load (IOPS)": loads})

    fig, ax = plt.subplots() # إنشاء الرسم البياني
    ax.bar(raid_levels, loads)
    ax.set_title("RAID Disk Load Comparison")
    ax.set_xlabel("RAID Level")
    ax.set_ylabel("Disk Load (IOPS)")
    plt.tight_layout() # بتظبط المسافات بين عناصر الرسم
    return result_df, fig

# مقارنة المساحة المتاحة
def calculate_usable_capacity(num_disks, disk_size_gb):
    if num_disks is None or disk_size_gb is None:
        return None, None, "Enter the number of disks and disk size."
# بتتاكد اان عدد الاقراص صحيح مش عشري
    if int(num_disks) != num_disks:
        return None, None, "Number of disks must be a whole number."
# بتحول عدد الاقارص ل ؤقم صحيح يعني يعتبر عدد الديسكات +1
    num_disks = int(num_disks)
    if num_disks < 4:
        return None, None, "Use at least 4 disks for this comparison."
    if disk_size_gb <= 0:
        return None, None, "Disk size must be greater than zero."
# دي المساحه الكليه للديسك في كل نوع RAID
    raw_capacity = num_disks * disk_size_gb
    raids = ["RAID 0", "RAID 5", "RAID 6"]
    usable = [
        usable_capacity_gb(num_disks, disk_size_gb, raid_level)
        for raid_level in raids
    ]
    # المساحة اللي مش متاحة لتخزين البيانات
    # دي المساحه المعموله لل parity
    redundancy = [raw_capacity - value for value in usable]
    redundancy_percent = [
        (value / raw_capacity) * 100 for value in redundancy
    ]
    # جدول المقارنة
    # الجدول الاول في capacity & storagetime
    result_df = pd.DataFrame({
        "RAID": raids,
        "Raw Capacity (GB)": [raw_capacity] * 3,
        "Usable Capacity (GB)": usable,
        "Redundancy Capacity (GB)": redundancy,
        "Redundancy (%)": [round(value, 2) for value in redundancy_percent],
    })
# الرسم البياني الي في capacity & storagetime
    fig, ax = plt.subplots() # إنشاء الرسم البياني
    ax.bar(raids, usable)
    ax.set_title("RAID Usable Capacity")
    ax.set_ylabel("Usable Capacity (GB)")
    plt.tight_layout() # بتظبط المسافات بين عناصر الرسم

    message = (
        "Theoretical capacity only.\n"
        "RAID 0 = n × disk size; RAID 5 = (n - 1) × disk size; "
        "RAID 6 = (n - 2) × disk size.\n"
        "Redundancy % = (Raw Capacity - Usable Capacity) / Raw Capacity × 100."
    )
    return result_df, fig, message
# بتحسب الووقت المتاخد عشان تطلع النواتج
def estimate_storage_time(file_path, transfer_rate_MBps, seek_ms, rpm):
    if file_path is None:
        return None, "Please upload a file first."
    if transfer_rate_MBps is None or transfer_rate_MBps <= 0:
        return None, "Transfer rate must be greater than zero."
    if seek_ms is None or seek_ms < 0:
        return None, "Seek time cannot be negative."
    if rpm is None or rpm <= 0:
        return None, "RPM must be greater than zero."

# بتستجعي الفانكشن من ملف البايثون الي اسمه داتا كلين
# اربع متغيرات علشان الفانكشن بترجع  اربع قيم 
    cleaned_df, _, _, _ = prepare_cleaned_data(file_path)
    # بتجيب امتداد الملف
    extension = os.path.splitext(file_path)[1].lower()
    # بتعمل مجلد مؤقت
    with tempfile.TemporaryDirectory() as temp_dir:
        # مكان و اسم الملف
        cleaned_path = os.path.join(temp_dir, "cleaned_dataset" + extension)
        save_cleaned_dataset(cleaned_df, cleaned_path, extension) # حفظ الملف 
        file_size_bytes = os.path.getsize(cleaned_path)  # بترجع حجم الملف بالبايت 

    transfer_ms = transfer_time_ms(file_size_bytes, transfer_rate_MBps)
    latency_ms = rotational_latency_ms(rpm)
    base_service_ms = service_time_ms(
        seek_ms, rpm, file_size_bytes, transfer_rate_MBps
    )

    # The write penalties are the same values taught in the RAID lab.
    raid_levels = ["RAID 0", "RAID 5", "RAID 6"]
    write_penalties = [write_penalty(raid_level) for raid_level in raid_levels]
    estimated_times = [
        base_service_ms * penalty for penalty in write_penalties # هنا بنحسب الوقت التقديري لكل ريد ليفل 
    ]
# االجدول الي ف اخر ال capacity & storagetime
    result_df = pd.DataFrame({
        "RAID": raid_levels,
        "Processed File Size (Bytes)": [file_size_bytes] * 3,
        "Transfer Time (ms)": [round(transfer_ms, 6)] * 3,
        "Average Rotational Latency (ms)": [round(latency_ms, 6)] * 3,
        "Seek Time (ms)": [seek_ms] * 3,
        "Base Service Time (ms)": [round(base_service_ms, 6)] * 3,
        "Write Penalty": write_penalties,
        "Estimated Storage Time (ms)": [round(value, 6) for value in estimated_times],
    })
    return result_df, (
        "Lab 3 service-time estimate combined with the Lab 5 write penalties (1, 4, 6). "
        "Transfer time uses the cleaned file size in bytes and MB/s converted to bytes/second. "
        "These are theoretical estimates, not measured physical-disk times; RAID 6 write penalty is an educational estimate."
    )