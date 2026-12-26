"""Gradio user interface for the Data Cleaning and RAID Simulator."""
import gradio as gr


from data_cleaning import load_and_clean, compare_storage_size # بنستورد من داتا كليننج الفانكشن 
from raid_calculations import (raid_load_comparison, calculate_usable_capacity, estimate_storage_time)
from raid_simulation import (
    run_raid_simulation, simulate_raid5_failure_recovery,
    recovery_history_summary, run_recovery_self_tests, simulation_summary
)
from reporting import export_full_report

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
        capacity_disks = gr.Number(label="Number of Disks (minimum 4)", value=4, precision=0) #الرقم بدون ارقام عشريه 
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

