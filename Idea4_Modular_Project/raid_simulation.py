"""RAID 0/5/6 virtual-disk simulation and RAID 5 recovery."""
import os
import json
import shutil
import tempfile
import time
import gradio as gr
import pandas as pd
import matplotlib.pyplot as plt

from data_cleaning import prepare_cleaned_data, save_cleaned_dataset
from raid_calculations import usable_capacity_gb, disk_load

# Store simulation history in the required Pandas DataFrame.
SIMULATION_COLUMNS = [
    "RunID", "RAID", "NumDisks", "BlockSizeKB", "TotalBlocks",
    "TotalTime_s", "IOPS_effective", "Throughput_MBps",
    "UsableCapacity_GB", "DiskLoad_IOPS"
]
simulation_runs = pd.DataFrame(columns=SIMULATION_COLUMNS)

RECOVERY_COLUMNS = ["RecoveryID", "RAID", "FailedDisk", "FileSize_Bytes", "RecoveredStripes", "RecoveryTime_s", "Status", "Verified"]
recovery_runs = pd.DataFrame(columns=RECOVERY_COLUMNS)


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

# RAID 6 dual-parity helpers adapted from the first reference simulation module.
# P uses XOR and Q uses Reed-Solomon arithmetic over GF(2^8).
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
