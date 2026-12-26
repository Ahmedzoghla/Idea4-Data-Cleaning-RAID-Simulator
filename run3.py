import os
import zipfile
import tempfile
import gradio as gr
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import time
import json
import shutil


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
    return (seek_ms + rotational_latency_ms(rpm) + transfer_time_ms(io_size_bytes, transfer_rate_MBps))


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
    if abs(read_ratio + write_ratio - 1.0) > 0.001:
        raise ValueError("Read and write ratios must add up to 1.")
    #   علشان نتأكد إن نسب القراءة والكتابة مجموعهم يساوي 1
    return total_workload_iops * (
        read_ratio + write_ratio * write_penalty(raid_level)
    )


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


#اول مراحل الداتا كلين 
def strip_text_columns(df):
    """Remove surrounding spaces and convert empty text fields to missing values."""
    text_columns = df.select_dtypes(include=["object"]).columns
    #   بيختار الأعمدة النصية فقط.

    for column in text_columns:
        df[column] = df[column].str.strip()  #   بيشيل المسافات الفارغة من أول ونهاية النصوص.

        df[column] = df[column].replace("", pd.NA)
                #   بيحوّل الخانات النصية الفارغة إلى Missing Values.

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
    #    بتفصل اسم الملف عن الامتداد و نخلي الامتداد حروف صغيره 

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


def raid_load_comparison(total_iops, read_ratio, write_ratio):
    if abs((read_ratio + write_ratio) - 1) > 0.011:
        raise gr.Error("Read Ratio + Write Ratio must equal 1.00.")
    raid_levels = ["RAID 0", "RAID 1", "RAID 5", "RAID 6"]
    loads = [
        disk_load(total_iops, read_ratio, write_ratio, raid_level)
        for raid_level in raid_levels
    ]
    result_df = pd.DataFrame({"RAID": raid_levels, "Disk Load (IOPS)": loads})

    fig, ax = plt.subplots()
    ax.bar(raid_levels, loads)
    ax.set_title("RAID Disk Load Comparison")
    ax.set_xlabel("RAID Level")
    ax.set_ylabel("Disk Load (IOPS)")
    plt.tight_layout()
    return result_df, fig


def xor(a, b):
    """XOR two equal-length binary strings (the method demonstrated in Lab 5)."""
    if len(a) != len(b):
        raise ValueError("XOR inputs must have the same length.")
    return ''.join('1' if x != y else '0' for x, y in zip(a, b))


def xor_parity(blocks):
    """Create parity by applying the Lab 5 binary-string XOR to equal-size blocks."""
    byte_blocks = []
    for block in blocks:
        if isinstance(block, bytes):
            byte_blocks.append(block)
        else:
            byte_blocks.append(str(block).encode("utf-8"))
    if not byte_blocks:
        return b""
    max_length = max(len(value) for value in byte_blocks)
    binary_blocks = [
        "".join(format(byte, "08b") for byte in value.ljust(max_length, b"\x00"))
        for value in byte_blocks
    ]
    parity_bits = binary_blocks[0]
    for value in binary_blocks[1:]:
        parity_bits = xor(parity_bits, value)
    return bytes(
        int(parity_bits[index:index + 8], 2)
        for index in range(0, len(parity_bits), 8)
    )



_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_gf_value = 1
for _gf_index in range(255):
    _GF_EXP[_gf_index] = _gf_value
    _GF_LOG[_gf_value] = _gf_index
    _gf_value <<= 1
    if _gf_value & 0x100:
        _gf_value ^= 0x11D
for _gf_index in range(255, 512):
    _GF_EXP[_gf_index] = _GF_EXP[_gf_index - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _gf_div(a, b):
    if b == 0:
        raise ZeroDivisionError("GF division by zero")
    if a == 0:
        return 0
    return _GF_EXP[(_GF_LOG[a] - _GF_LOG[b]) % 255]


def _xor_bytes(chunks, size=None):
    length = size if size is not None else max((len(chunk) for chunk in chunks), default=0)
    result = bytearray(length)
    for chunk in chunks:
        for index, value in enumerate(chunk[:length]):
            result[index] ^= value
    return bytes(result)


def _weighted_xor(chunks, coefficients, size):
    result = bytearray(size)
    for chunk, coefficient in zip(chunks, coefficients):
        for index, value in enumerate(chunk):
            result[index] ^= _gf_mul(value, coefficient)
    return bytes(result)


def _make_raid6_stripe(data_chunks, num_disks, stripe_index, block_size):
    p_disk = stripe_index % num_disks
    q_disk = (p_disk + 1) % num_disks
    shards = [None] * num_disks
    data_disks = [disk for disk in range(num_disks) if disk not in (p_disk, q_disk)]
    padded = [chunk.ljust(block_size, b"\0") for chunk in data_chunks]
    for disk, chunk in zip(data_disks, padded):
        shards[disk] = chunk
    shards[p_disk] = _xor_bytes(padded, block_size)
    coefficients = [_GF_EXP[index] for index in range(len(padded))]
    shards[q_disk] = _weighted_xor(padded, coefficients, block_size)
    return shards


def rebuild_raid6(data_blocks_and_parity, missing_disk_indices, stripe_index=0):
    """Rebuild one or two missing RAID 6 shards from one stripe."""
    shards = list(data_blocks_and_parity)
    missing = sorted(index for index, shard in enumerate(shards) if shard is None)
    if len(shards) < 4 or len(missing) > 2:
        raise ValueError("RAID 6 requires at least four disks and supports up to two failures.")
    if missing != sorted(missing_disk_indices):
        raise ValueError("Missing disk indexes do not match the None entries.")
    if not missing:
        return shards

    known_shard = next((shard for shard in shards if shard is not None), None)
    if known_shard is None:
        raise ValueError("No surviving RAID 6 shards are available.")
    block_size = len(known_shard)
    p_disk = stripe_index % len(shards)
    q_disk = (p_disk + 1) % len(shards)
    data_disks = [disk for disk in range(len(shards)) if disk not in (p_disk, q_disk)]
    missing_data = [disk for disk in missing if disk in data_disks]

    if len(missing_data) == 1:
        target = missing_data[0]
        known_disks = [disk for disk in data_disks if disk != target]
        if shards[p_disk] is not None:
            shards[target] = _xor_bytes(
                [shards[p_disk]] + [shards[disk] for disk in known_disks], block_size
            )
        elif shards[q_disk] is not None:
            known_data = [shards[disk] for disk in known_disks]
            known_q = _weighted_xor(
                known_data,
                [_GF_EXP[data_disks.index(disk)] for disk in known_disks],
                block_size,
            )
            residual = _xor_bytes([shards[q_disk], known_q], block_size)
            coefficient = _GF_EXP[data_disks.index(target)]
            shards[target] = bytes(_gf_div(value, coefficient) for value in residual)
        else:
            raise ValueError("Both RAID 6 parity blocks are missing.")
    elif len(missing_data) == 2:
        first, second = missing_data
        known = [disk for disk in data_disks if disk not in missing_data]
        p_residual = _xor_bytes(
            [shards[p_disk]] + [shards[disk] for disk in known], block_size
        )
        known_q = _weighted_xor(
            [shards[disk] for disk in known],
            [_GF_EXP[data_disks.index(disk)] for disk in known],
            block_size,
        )
        q_residual = _xor_bytes([shards[q_disk], known_q], block_size)
        a = _GF_EXP[data_disks.index(first)]
        b = _GF_EXP[data_disks.index(second)]
        denominator = a ^ b
        first_data = bytearray(block_size)
        second_data = bytearray(block_size)
        for position in range(block_size):
            first_data[position] = _gf_div(
                q_residual[position] ^ _gf_mul(b, p_residual[position]), denominator
            )
            second_data[position] = p_residual[position] ^ first_data[position]
        shards[first] = bytes(first_data)
        shards[second] = bytes(second_data)

    if p_disk in missing:
        shards[p_disk] = _xor_bytes([shards[disk] for disk in data_disks], block_size)
    if q_disk in missing:
        data = [shards[disk] for disk in data_disks]
        coefficients = [_GF_EXP[index] for index in range(len(data))]
        shards[q_disk] = _weighted_xor(data, coefficients, block_size)
    return shards


def simulate_raid0(data, num_disks=4):
    # Lab 5: round-robin striping, generalized to the selected virtual-disk count.
    if num_disks < 2:
        raise ValueError("RAID simulation requires at least two disks.")
    disks = [[] for _ in range(num_disks)]
    for i, block in enumerate(data):
        disks[i % num_disks].append(block)
    return disks


def simulate_raid5(data, num_disks=4):
    # Lab 5: data disks plus one XOR parity disk (the supplied example is 3+1).
    if num_disks < 3:
        raise ValueError("RAID 5 requires at least three disks.")
    data_disk_count = num_disks - 1
    disks = [[] for _ in range(num_disks)]
    for start in range(0, len(data), data_disk_count):
        stripe = data[start:start + data_disk_count]
        for disk_index, block in enumerate(stripe):
            disks[disk_index].append(block)
        disks[-1].append(xor_parity(stripe))
    return disks


def simulate_raid6_demo(data, num_disks=4):
    """Create real RAID 6 P/Q dual parity for each stripe."""
    if num_disks < 4:
        raise ValueError("RAID 6 requires at least four disks.")
    data_per_stripe = num_disks - 2
    disks = [[] for _ in range(num_disks)]
    block_size = max((len(block) for block in data), default=1)

    for stripe_index, start in enumerate(range(0, len(data), data_per_stripe)):
        stripe = data[start:start + data_per_stripe]
        stripe = stripe + [b""] * (data_per_stripe - len(stripe))
        shards = _make_raid6_stripe(stripe, num_disks, stripe_index, block_size)
        for disk_index in range(num_disks):
            disks[disk_index].append(shards[disk_index])
    return disks


def write_virtual_disks(disks, folder, raid_name):
    """Write each simulated disk to a separate file using Lab 4 file operations."""
    raid_folder = os.path.join(folder, raid_name.replace(" ", "_").replace("(", "").replace(")", ""))
    os.makedirs(raid_folder, exist_ok=True)
    for disk_index, disk in enumerate(disks):
        disk_path = os.path.join(raid_folder, "disk" + str(disk_index + 1) + ".txt")
        with open(disk_path, "w", encoding="utf-8") as disk_file:
            for block in disk:
                if isinstance(block, bytes):
                    block = block.hex()
                disk_file.write(str(block) + "\n")
    return raid_folder


# Store simulation history in the required Pandas DataFrame.
SIMULATION_COLUMNS = [
    "RunID", "RAID", "NumDisks", "BlockSizeKB", "TotalBlocks",
    "TotalTime_s", "IOPS_effective", "Throughput_MBps",
    "UsableCapacity_GB", "DiskLoad_IOPS"
]
simulation_runs = pd.DataFrame(columns=SIMULATION_COLUMNS)

RECOVERY_COLUMNS = ["RecoveryID", "RAID", "FailedDisk", "FileSize_Bytes", "RecoveredStripes", "RecoveryTime_s", "Status", "Verified"]
recovery_runs = pd.DataFrame(columns=RECOVERY_COLUMNS)


def run_raid_simulation(file_path, total_iops=400, read_ratio=0.75, write_ratio=0.25,
                        num_disks=4, disk_size_gb=200):
    global simulation_runs
    if file_path is None:
        return None, "Please upload a CSV or TXT file first."
    if abs((read_ratio + write_ratio) - 1) > 0.011:
        raise gr.Error("Read Ratio + Write Ratio must equal 1.00.")
    if num_disks is None or int(num_disks) != num_disks or num_disks < 4:
        raise gr.Error("Number of disks must be a whole number of at least 4.")
    if disk_size_gb is None or disk_size_gb <= 0:
        raise gr.Error("Disk size must be greater than zero.")
    num_disks = int(num_disks)

    cleaned_df, _, _, _ = prepare_cleaned_data(file_path)
    if len(cleaned_df) == 0:
        return None, "The selected file has no data to simulate."

    extension = os.path.splitext(file_path)[1].lower()
    with tempfile.TemporaryDirectory() as cleaned_temp:
        cleaned_path = os.path.join(cleaned_temp, "cleaned_input" + extension)
        save_cleaned_dataset(cleaned_df, cleaned_path, extension)
        with open(cleaned_path, "rb") as cleaned_file:
            cleaned_bytes = cleaned_file.read()

    block_size_bytes = 64 * 1024
    data = [cleaned_bytes[i:i + block_size_bytes]
            for i in range(0, len(cleaned_bytes), block_size_bytes)]
    if not data:
        return None, "The cleaned dataset is empty after saving."

    simulation_results = []
    raid_methods = [
        ("RAID 0", simulate_raid0, 1, 0),
        ("RAID 5", simulate_raid5, 4, 1),
        ("RAID 6", simulate_raid6_demo, 6, 2),
    ]
    total_bytes = sum(len(block) for block in data)
    run_id = int(time.time() * 1000000)

    with tempfile.TemporaryDirectory() as virtual_storage:
        for raid_name, raid_function, penalty, parity_disks in raid_methods:
            start_time = time.perf_counter()
            disks = raid_function(data, num_disks)
            write_virtual_disks(disks, virtual_storage, raid_name)
            total_time = time.perf_counter() - start_time
            throughput = (total_bytes / (1024 * 1024)) / total_time if total_time > 0 else 0
            effective_iops = len(data) / total_time if total_time > 0 else 0
            usable_capacity = usable_capacity_gb(num_disks, float(disk_size_gb), raid_name)
            disk_load_iops = disk_load(total_iops, read_ratio, write_ratio, raid_name)
            simulation_results.append({
                "RunID": run_id,
                "RAID": raid_name,
                "NumDisks": num_disks,
                "BlockSizeKB": 64,
                "TotalBlocks": len(data),
                "TotalTime_s": total_time,
                "IOPS_effective": effective_iops,
                "Throughput_MBps": throughput,
                "UsableCapacity_GB": usable_capacity,
                "DiskLoad_IOPS": disk_load_iops,
                **{"Disk " + str(index + 1) + " blocks": len(disk_blocks)
                   for index, disk_blocks in enumerate(disks)},
            })

    run_df = pd.DataFrame(simulation_results)
    if simulation_runs.empty:
        simulation_runs = run_df[SIMULATION_COLUMNS].copy()
    else:
        simulation_runs = pd.concat([simulation_runs, run_df[SIMULATION_COLUMNS]], ignore_index=True)
    message = (
        "Virtual disk simulation completed using separate files for each disk.\n"
        "Each cleaned file was divided into 64 KB byte blocks. RAID 0 uses round-robin striping. "
        "RAID 5 uses (N-1) data blocks plus one XOR parity block per stripe, extending the supplied Lab 5 3+1 example to the selected disk count.\n"
        "RAID 6 uses genuine P/Q dual parity: P is XOR and Q uses GF(2^8) arithmetic.\n"
        "Timing measures local virtual-file creation; it is not physical RAID hardware performance."
    )
    return run_df, message


def simulate_raid5_failure_recovery(file_path, failed_disk):
    """Build a four-disk RAID 5 set, remove one disk, rebuild it with XOR, verify bytes."""
    global recovery_runs
    if file_path is None:
        raise gr.Error("Upload a CSV or TXT file first.")
    if failed_disk not in ["Disk 1", "Disk 2", "Disk 3", "Disk 4"]:
        raise gr.Error("Choose a valid failed disk.")

    cleaned_df, _, _, _ = prepare_cleaned_data(file_path)
    if os.path.splitext(file_path)[1].lower() == ".csv":
        blocks = [str(row).encode("utf-8") for row in cleaned_df.values.tolist()]
    else:
        blocks = [str(line).encode("utf-8") for line in cleaned_df["Text"].tolist()]
    if not blocks:
        raise gr.Error("The cleaned dataset contains no blocks.")

    failed_index = int(failed_disk.split()[1]) - 1
    start_time = time.perf_counter()
    with tempfile.TemporaryDirectory() as temp_dir:
        disk_dirs = []
        for disk_index in range(4):
            disk_dir = os.path.join(temp_dir, "disk" + str(disk_index + 1))
            os.makedirs(disk_dir)
            disk_dirs.append(disk_dir)

        # Lab 5 layout: three data blocks and one XOR parity block per stripe.
        stripe_count = (len(blocks) + 2) // 3
        original_disk_contents = [[] for _ in range(4)]
        for stripe_index in range(stripe_count):
            stripe = blocks[stripe_index * 3:(stripe_index + 1) * 3]
            parity_bytes = xor_parity(stripe)
            for data_disk in range(3):
                if data_disk < len(stripe):
                    original_disk_contents[data_disk].append({"data": stripe[data_disk].hex(), "length": len(stripe[data_disk])})
                else:
                    original_disk_contents[data_disk].append(None)
            original_disk_contents[3].append({"parity": parity_bytes.hex(), "lengths": [len(item) for item in stripe]})

        # Persist the virtual disks using Lab 4 open(..., 'w') file operations.
        for disk_index, records in enumerate(original_disk_contents):
            with open(os.path.join(disk_dirs[disk_index], "blocks.json"), "w", encoding="utf-8") as disk_file:
                json.dump(records, disk_file)

        # Simulate failure by deleting the selected virtual disk directory.
        shutil.rmtree(disk_dirs[failed_index])
        os.makedirs(disk_dirs[failed_index])
        rebuilt_records = []

        for stripe_index in range(stripe_count):
            if failed_index == 3:
                data_values = []
                for data_disk in range(3):
                    record = original_disk_contents[data_disk][stripe_index]
                    if record is not None:
                        data_values.append(bytes.fromhex(record["data"]))
                parity_bytes = xor_parity(data_values)
                rebuilt_records.append({"parity": parity_bytes.hex(), "lengths": [len(value) for value in data_values]})
            else:
                parity_record = original_disk_contents[3][stripe_index]
                parity_bytes = bytes.fromhex(parity_record["parity"])
                parity_bits = "".join(format(byte, "08b") for byte in parity_bytes)
                recovered_bits = parity_bits
                for data_disk in range(3):
                    if data_disk == failed_index:
                        continue
                    record = original_disk_contents[data_disk][stripe_index]
                    if record is not None:
                        other = bytes.fromhex(record["data"])
                        padded = other.ljust(len(parity_bytes), b"\x00")
                        other_bits = "".join(format(byte, "08b") for byte in padded)
                        recovered_bits = xor(recovered_bits, other_bits)
                recovered_bytes = bytes(int(recovered_bits[i:i + 8], 2) for i in range(0, len(recovered_bits), 8))
                if failed_index < len(parity_record["lengths"]):
                    original_length = parity_record["lengths"][failed_index]
                    rebuilt_records.append({"data": recovered_bytes[:original_length].hex(), "length": original_length})
                else:
                    rebuilt_records.append(None)

        with open(os.path.join(disk_dirs[failed_index], "blocks.json"), "w", encoding="utf-8") as rebuilt_file:
            json.dump(rebuilt_records, rebuilt_file)

        # Verify the rebuilt data/parity against the original virtual-disk records.
        with open(os.path.join(disk_dirs[failed_index], "blocks.json"), "r", encoding="utf-8") as rebuilt_file:
            saved_records = json.load(rebuilt_file)
        success = saved_records == original_disk_contents[failed_index]

    recovery_time = time.perf_counter() - start_time
    file_size = os.path.getsize(file_path)
    recovery_row = {
        "RecoveryID": int(time.time() * 1000000),
        "RAID": "RAID 5",
        "FailedDisk": failed_disk,
        "FileSize_Bytes": file_size,
        "RecoveredStripes": len(rebuilt_records),
        "RecoveryTime_s": recovery_time,
        "Status": "SUCCESS" if success else "FAILED",
        "Verified": bool(success),
    }
    if recovery_runs.empty:
        recovery_runs = pd.DataFrame([recovery_row], columns=RECOVERY_COLUMNS)
    else:
        recovery_runs = pd.concat([recovery_runs, pd.DataFrame([recovery_row])], ignore_index=True)
    return (
        "RAID 5 Disk Failure & Recovery\n"
        + "Failed disk: " + failed_disk + "\n"
        + "Recovery status: " + ("SUCCESS" if success else "FAILED") + "\n"
        + "Recovered stripes: " + str(len(rebuilt_records)) + "\n"
        + "Recovery time (seconds): " + str(round(recovery_time, 6)) + "\n"
        + "Verification: rebuilt virtual-disk records " + ("match" if success else "do not match") + " the originals.\n"
        + "Recovery result has been added to Recovery History.\n"
        + "Note: This is a four-disk educational RAID 5 simulation using the Lab 5 XOR method."
    )


def recovery_history_summary():
    if recovery_runs.empty:
        return None, None, "No recovery operations have been recorded yet."
    fig, ax = plt.subplots()
    ax.plot(recovery_runs["FileSize_Bytes"], recovery_runs["RecoveryTime_s"], marker="o")
    ax.set_title("RAID 5 Recovery Time vs File Size")
    ax.set_xlabel("File Size (Bytes)")
    ax.set_ylabel("Recovery Time (seconds)")
    ax.grid(True)
    plt.tight_layout()
    summary = recovery_runs[["RecoveryTime_s", "FileSize_Bytes", "RecoveredStripes"]].agg(["mean", "std", "min", "max"]).round(6).to_string()
    return recovery_runs.copy(), fig, summary


def run_recovery_self_tests():
    """Run the four-disk recovery checks against a small temporary CSV dataset."""
    global recovery_runs
    import tempfile
    import pandas as pd
    saved_recovery_runs = recovery_runs.copy()
    with tempfile.TemporaryDirectory() as test_dir:
        test_path = os.path.join(test_dir, "recovery_test.csv")
        pd.DataFrame({"ID": [1, 2, 3, 4, 5], "Value": ["alpha", "beta", "gamma", "delta", "epsilon"]}).to_csv(test_path, index=False)
        test_results = []
        for disk in ["Disk 1", "Disk 2", "Disk 3", "Disk 4"]:
            before_count = len(recovery_runs)
            result = simulate_raid5_failure_recovery(test_path, disk)
            test_results.append({"Test": "Rebuild " + disk, "Passed": "Recovery status: SUCCESS" in result and "match the originals" in result})
        # Check that Lab 4 file writing creates every virtual disk correctly.
        for repeat in range(2):
            test_disks = simulate_raid0(["A", "B", "C", "D"])
            with tempfile.TemporaryDirectory() as test_folder:
                disk_folder = write_virtual_disks(test_disks, test_folder, "Disk_Test_" + str(repeat))
                passed = all(os.path.exists(os.path.join(disk_folder, "disk" + str(i + 1) + ".txt")) for i in range(4))
                test_results.append({"Test": "Virtual disk file test " + str(repeat + 1), "Passed": passed})
        recovery_runs = saved_recovery_runs
        return pd.DataFrame(test_results)


def simulation_summary():
    if simulation_runs.empty:
        return None, "No simulation runs have been recorded yet."
    metrics = ["TotalTime_s", "IOPS_effective", "Throughput_MBps", "UsableCapacity_GB", "DiskLoad_IOPS"]
    return simulation_runs.copy(), simulation_runs[metrics].agg(["mean", "std", "min", "max"]).round(4).to_string()

def calculate_usable_capacity(num_disks, disk_size_gb):
    if num_disks is None or disk_size_gb is None:
        return None, None, "Enter the number of disks and disk size."
    if int(num_disks) != num_disks:
        return None, None, "Number of disks must be a whole number."

    num_disks = int(num_disks)
    if num_disks < 4:
        return None, None, "Use at least 4 disks for this comparison."
    if disk_size_gb <= 0:
        return None, None, "Disk size must be greater than zero."

    raw_capacity = num_disks * disk_size_gb
    raids = ["RAID 0", "RAID 5", "RAID 6"]
    usable = [
        usable_capacity_gb(num_disks, disk_size_gb, raid_level)
        for raid_level in raids
    ]
    redundancy = [raw_capacity - value for value in usable]
    redundancy_percent = [
        (value / raw_capacity) * 100 for value in redundancy
    ]

    result_df = pd.DataFrame({
        "RAID": raids,
        "Raw Capacity (GB)": [raw_capacity] * 3,
        "Usable Capacity (GB)": usable,
        "Redundancy Capacity (GB)": redundancy,
        "Redundancy (%)": [round(value, 2) for value in redundancy_percent],
    })

    fig, ax = plt.subplots()
    ax.bar(raids, usable)
    ax.set_title("RAID Usable Capacity")
    ax.set_ylabel("Usable Capacity (GB)")
    plt.tight_layout()

    message = (
        "Theoretical capacity only.\n"
        "RAID 0 = n × disk size; RAID 5 = (n - 1) × disk size; "
        "RAID 6 = (n - 2) × disk size.\n"
        "Redundancy % = (Raw Capacity - Usable Capacity) / Raw Capacity × 100."
    )
    return result_df, fig, message


def estimate_storage_time(file_path, transfer_rate_MBps, seek_ms, rpm):
    if file_path is None:
        return None, "Please upload a file first."
    if transfer_rate_MBps is None or transfer_rate_MBps <= 0:
        return None, "Transfer rate must be greater than zero."
    if seek_ms is None or seek_ms < 0:
        return None, "Seek time cannot be negative."
    if rpm is None or rpm <= 0:
        return None, "RPM must be greater than zero."

    cleaned_df, _, _, _ = prepare_cleaned_data(file_path)
    extension = os.path.splitext(file_path)[1].lower()
    with tempfile.TemporaryDirectory() as temp_dir:
        cleaned_path = os.path.join(temp_dir, "cleaned_dataset" + extension)
        save_cleaned_dataset(cleaned_df, cleaned_path, extension)
        file_size_bytes = os.path.getsize(cleaned_path)

    transfer_ms = transfer_time_ms(file_size_bytes, transfer_rate_MBps)
    latency_ms = rotational_latency_ms(rpm)
    base_service_ms = service_time_ms(
        seek_ms, rpm, file_size_bytes, transfer_rate_MBps
    )

    # The write penalties are the same values taught in the RAID lab.
    raid_levels = ["RAID 0", "RAID 5", "RAID 6"]
    write_penalties = [write_penalty(raid_level) for raid_level in raid_levels]
    estimated_times = [
        base_service_ms * penalty for penalty in write_penalties
    ]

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


def export_full_report(file_path, output_folder, num_disks, disk_size_gb,
                       transfer_rate_MBps, seek_ms, rpm):
    if file_path is None:
        raise gr.Error("Upload a CSV or TXT file first.")
    if not output_folder or not output_folder.strip():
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
    os.makedirs(output_folder, exist_ok=True)

    cleaned_df, before_rows, after_missing, duplicate_count = prepare_cleaned_data(file_path)
    simulation_df, simulation_message = run_raid_simulation(file_path, num_disks=int(num_disks), disk_size_gb=float(disk_size_gb))
    recovery_df = recovery_runs.copy()
    extension = os.path.splitext(file_path)[1].lower()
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
    plt.tight_layout()
    size_png = os.path.join(output_folder, "file_size_comparison.png")
    size_fig.savefig(size_png)
    plt.close(size_fig)

    capacity_fig, capacity_ax = plt.subplots()
    capacity_ax.bar(raids, usable)
    capacity_ax.set_title("RAID Usable Capacity Comparison")
    capacity_ax.set_ylabel("GB")
    plt.tight_layout()
    capacity_png = os.path.join(output_folder, "raid_capacity_comparison.png")
    capacity_fig.savefig(capacity_png)
    plt.close(capacity_fig)

    recovery_png = os.path.join(output_folder, "raid_recovery_time.png")
    recovery_fig, recovery_ax = plt.subplots()
    if not recovery_df.empty:
        recovery_ax.plot(recovery_df["FileSize_Bytes"], recovery_df["RecoveryTime_s"], marker="o")
    else:
        recovery_ax.text(0.5, 0.5, "No recovery tests recorded", ha="center", va="center")
    recovery_ax.set_title("RAID 5 Recovery Time vs File Size")
    recovery_ax.set_xlabel("File Size (Bytes)")
    recovery_ax.set_ylabel("Recovery Time (seconds)")
    recovery_ax.grid(True)
    plt.tight_layout()
    recovery_fig.savefig(recovery_png)
    plt.close(recovery_fig)

    source_name = os.path.basename(file_path)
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


with gr.Blocks(title="Data Cleaning & RAID Storage Efficiency Simulator") as demo:
    gr.Markdown("# Data Cleaning & RAID Storage Efficiency Simulator")
    gr.Markdown(
        "Upload CSV/TXT, clean the data, compare file sizes, simulate 64 KB data blocks, "
        "and calculate RAID capacity, redundancy and estimated storage time. RAID 6 uses P/Q dual parity."
    )

    uploaded_file = gr.File(
        label="Load Dataset (CSV or TXT)",
        file_types=[".csv", ".txt"],
        type="filepath"
    )

    with gr.Tab("Data Cleaning"):
        load_button = gr.Button("Load and Clean")
        dataset_output = gr.Dataframe(label="Cleaned Dataset Preview")
        status_output = gr.Textbox(label="Cleaning Status", lines=5)
        load_button.click(load_and_clean, inputs=uploaded_file,
                          outputs=[dataset_output, status_output])

        size_button = gr.Button("Compare File Sizes")
        size_table = gr.Dataframe(label="File Size and Cleaning Results")
        size_graph = gr.Plot(label="File Size Comparison")
        size_status = gr.Textbox(label="Explanation", lines=3)
        size_button.click(compare_storage_size, inputs=uploaded_file,
                          outputs=[size_table, size_graph, size_status])

    with gr.Tab("RAID Simulation"):
        total_iops = gr.Slider(0, 10000, value=400, label="Total IOPS")
        read_ratio = gr.Slider(0, 1, value=0.75, step=0.01, label="Read Ratio")
        write_ratio = gr.Slider(0, 1, value=0.25, step=0.01, label="Write Ratio")
        raid_load_button = gr.Button("Calculate RAID Disk Load")
        raid_load_table = gr.Dataframe(label="RAID Load Table")
        raid_load_graph = gr.Plot(label="RAID Load Graph")
        raid_load_button.click(raid_load_comparison,
                               inputs=[total_iops, read_ratio, write_ratio],
                               outputs=[raid_load_table, raid_load_graph])

        simulation_button = gr.Button("Run RAID 0, RAID 5 and RAID 6 Simulation")
        simulation_table = gr.Dataframe(label="RAID Distribution and Execution Time")
        simulation_status = gr.Textbox(label="Simulation Notes", lines=5)
        simulation_button.click(run_raid_simulation,
                                inputs=[uploaded_file, total_iops, read_ratio, write_ratio],
                                outputs=[simulation_table, simulation_status])

        gr.Markdown("### RAID 5 Disk Failure & Recovery (Lab 5 XOR)")
        failed_disk = gr.Dropdown(["Disk 1", "Disk 2", "Disk 3", "Disk 4"],
                                  value="Disk 1", label="Select Failed Disk")
        recovery_button = gr.Button("Simulate Disk Failure and Rebuild")
        recovery_status = gr.Textbox(label="Recovery Result", lines=7)
        recovery_button.click(simulate_raid5_failure_recovery,
                              inputs=[uploaded_file, failed_disk],
                              outputs=recovery_status)
        recovery_history_button = gr.Button("Show Recovery History and Chart")
        recovery_history_table = gr.Dataframe(label="RAID 5 Recovery History")
        recovery_history_plot = gr.Plot(label="Recovery Time vs File Size")
        recovery_history_status = gr.Textbox(label="Recovery Summary Statistics", lines=5)
        recovery_history_button.click(recovery_history_summary, inputs=[],
                                      outputs=[recovery_history_table, recovery_history_plot, recovery_history_status])
        self_test_button = gr.Button("Run Recovery and File Tests")
        self_test_table = gr.Dataframe(label="Automatic Test Results")
        self_test_button.click(run_recovery_self_tests, inputs=[], outputs=self_test_table)

        gr.Markdown("### Simulation History")
        history_button = gr.Button("Show Recorded Runs and Summary")
        history_table = gr.Dataframe(label="Simulation Runs DataFrame")
        history_summary = gr.Textbox(label="Summary Statistics (mean / std / min / max)", lines=6)
        history_button.click(simulation_summary, inputs=[],
                             outputs=[history_table, history_summary])

    with gr.Tab("Capacity & Storage Time"):
        capacity_disks = gr.Number(label="Number of Disks (minimum 4)", value=4, precision=0)
        capacity_disk_size = gr.Number(label="Disk Size (GB)", value=200)
        capacity_button = gr.Button("Calculate RAID 0/5/6 Capacity")
        capacity_table = gr.Dataframe(label="Usable Capacity and Redundancy")
        capacity_graph = gr.Plot(label="RAID Capacity Graph")
        capacity_status = gr.Textbox(label="Capacity Notes", lines=4)
        capacity_button.click(calculate_usable_capacity,
                              inputs=[capacity_disks, capacity_disk_size],
                              outputs=[capacity_table, capacity_graph, capacity_status])

        gr.Markdown("### Disk Time Parameters (Lab 3)")
        transfer_rate = gr.Number(label="Transfer Rate (MB/s)", value=40)
        seek_time = gr.Number(label="Average Seek Time (ms)", value=5)
        rpm = gr.Number(label="Disk RPM", value=15000)
        time_button = gr.Button("Estimate Storage Time")
        time_table = gr.Dataframe(label="Estimated Storage Time for RAID 0, 5 and 6")
        time_status = gr.Textbox(label="Calculation Notes and Assumptions", lines=4)
        time_button.click(estimate_storage_time,
                          inputs=[uploaded_file, transfer_rate, seek_time, rpm],
                          outputs=[time_table, time_status])

    with gr.Tab("Export Report"):
        gr.Markdown(
            "Enter a folder path on the computer running this app. "
            "The application will create the folder if it does not exist."
        )
        output_folder = gr.Textbox(label="Export Folder Path", value="reports")
        export_disks = gr.Number(label="Number of Disks (minimum 4)", value=4, precision=0)
        export_disk_size = gr.Number(label="Disk Size (GB)", value=200)
        export_transfer = gr.Number(label="Transfer Rate (MB/s)", value=40)
        export_seek = gr.Number(label="Average Seek Time (ms)", value=5)
        export_rpm = gr.Number(label="Disk RPM", value=15000)
        export_button = gr.Button("Export Complete Report")
        export_file = gr.File(label="Download ZIP Report")
        export_status = gr.Textbox(label="Export Status", lines=4)
        export_button.click(
            export_full_report,
            inputs=[uploaded_file, output_folder, export_disks, export_disk_size,
                    export_transfer, export_seek, export_rpm],
            outputs=[export_file, export_status]
        )


if __name__ == "__main__":
    demo.launch()
