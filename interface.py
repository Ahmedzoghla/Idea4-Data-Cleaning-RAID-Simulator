import gradio as gr


def create_interface(api):
    """Build the UI using the functions and shared state from the original script."""

    css = """
    :root {
        color-scheme: dark;
        --app-bg: #0b1220;
        --panel-bg: #17263a;
        --panel-bg-2: #1d3047;
        --panel-border: #344a63;
        --accent: #16b8ad;
        --text-main: #f8fafc;
        --text-muted: #c2cfdf;

        /* Gradio theme variables */
        --body-background-fill: #0b1220;
        --body-text-color: #f8fafc;
        --block-background-fill: #17263a;
        --block-label-background-fill: #17263a;
        --block-label-text-color: #eaf2fb;
        --block-title-text-color: #ffffff;
        --input-background-fill: #0f1b2b;
        --input-background-fill-hover: #14243a;
        --input-text-color: #f8fafc;
        --input-placeholder-color: #9fb0c5;
        --border-color-primary: #3b526d;
        --border-color-accent: #16b8ad;
        --button-primary-background-fill: #0eaaa2;
        --button-primary-background-fill-hover: #0b918b;
        --button-primary-text-color: #ffffff;
        --button-secondary-background-fill: #263b53;
        --button-secondary-text-color: #f1f5f9;
        --panel-background-fill: #17263a;
    }

    html, body, #root, #root > *, .app, .main, .contain,
    .gradio-container, .gradio-container > .main {
        width: 100% !important;
        min-width: 100% !important;
        max-width: none !important;
        margin: 0 !important;
        background: #0b1220 !important;
        color: #f8fafc !important;
    }

    #root, #root > div, .app, .main, .contain {
        flex: 1 1 100% !important;
    }

    body {
        overflow-x: hidden !important;
        font-family: Inter, "Segoe UI", Arial, sans-serif !important;
    }

    .gradio-container {
        box-sizing: border-box !important;
        padding: 18px 24px 28px !important;
    }

    .gradio-container .main,
    .gradio-container .contain,
    .gradio-container .wrap,
    .gradio-container .form {
        max-width: none !important;
    }

    .gradio-container *, .gradio-container *::before, .gradio-container *::after {
        box-sizing: border-box;
    }

    /* Make all default Gradio text readable */
    .gradio-container,
    .gradio-container p,
    .gradio-container span,
    .gradio-container label,
    .gradio-container .prose,
    .gradio-container .markdown,
    .gradio-container h1,
    .gradio-container h2,
    .gradio-container h3,
    .gradio-container h4,
    .gradio-container small {
        color: #eaf2fb;
    }

    .gradio-container .wrap,
    .gradio-container .block,
    .gradio-container .form,
    .gradio-container .panel,
    .gradio-container [data-testid="block"],
    .gradio-container [data-testid="form"] {
        background-color: #17263a !important;
        border-color: #344a63 !important;
    }

    .hero {
        width: 100%;
        padding: 30px 34px;
        border: 1px solid #31566a;
        border-radius: 20px;
        background: linear-gradient(115deg, #1c3853 0%, #1c3946 55%, #174744 100%) !important;
        margin-bottom: 20px;
        box-shadow: 0 12px 30px rgba(0, 0, 0, .20);
    }

    .hero h1 {
        margin: 0 0 9px 0;
        font-size: 31px;
        font-weight: 750;
        color: #ffffff !important;
    }

    .hero p {
        margin: 0;
        color: #d5e3f1 !important;
        font-size: 14px;
        line-height: 1.7;
    }

    .section-card {
        border: 1px solid #344a63 !important;
        border-radius: 16px !important;
        background: #17263a !important;
        padding: 18px !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, .14);
    }

    /* File upload: override Gradio's default white drop zone */
    .gradio-container [data-testid="file"],
    .gradio-container [data-testid="file"] > *,
    .gradio-container [data-testid="file"] .wrap,
    .gradio-container [data-testid="file"] .upload-container,
    .gradio-container [data-testid="file"] .file-preview,
    .gradio-container [data-testid="file"] .file-preview *,
    .gradio-container .upload-container,
    .gradio-container .file-preview,
    .gradio-container .file-preview *,
    .gradio-container .file-upload,
    .gradio-container .file-dropzone,
    .gradio-container div:has(> input[type="file"]) {
        background: #0f1b2b !important;
        background-color: #0f1b2b !important;
        color: #eaf2fb !important;
        border-color: #405873 !important;
        box-shadow: none !important;
    }

    .gradio-container [data-testid="file"] {
        width: 100% !important;
        border: 1px dashed #58718d !important;
        border-radius: 12px !important;
        overflow: hidden !important;
    }

    .gradio-container [data-testid="file"] button,
    .gradio-container [data-testid="file"] span,
    .gradio-container [data-testid="file"] p {
        color: #eaf2fb !important;
    }

    .gradio-container [data-testid="file"] svg {
        color: #55d6cf !important;
        fill: none !important;
    }

    /* Inputs and output areas */
    .gradio-container input,
    .gradio-container textarea,
    .gradio-container select,
    .gradio-container [role="textbox"] {
        background: #0f1b2b !important;
        color: #f8fafc !important;
        border: 1px solid #405873 !important;
        border-radius: 9px !important;
    }

    .gradio-container input::placeholder,
    .gradio-container textarea::placeholder {
        color: #9fb0c5 !important;
        opacity: 1 !important;
    }

    .gradio-container .label-wrap,
    .gradio-container .label-wrap span,
    .gradio-container label span {
        color: #eaf2fb !important;
    }

    /* Dataframes */
    .gradio-container .table-wrap,
    .gradio-container .dataframe,
    .gradio-container table,
    .gradio-container thead,
    .gradio-container tbody,
    .gradio-container tr {
        background: #122033 !important;
        color: #f1f5f9 !important;
        border-color: #405873 !important;
    }

    .gradio-container th {
        background: #203750 !important;
        color: #ffffff !important;
    }

    .gradio-container td {
        background: #14253a !important;
        color: #f1f5f9 !important;
    }

    /* Tabs */
    .tabs {
        width: 100% !important;
        border: 0 !important;
    }

    button[role="tab"] {
        background: #1a2b40 !important;
        color: #d4dfed !important;
        border: 1px solid #344a63 !important;
        border-radius: 9px 9px 0 0 !important;
    }

    button[role="tab"][aria-selected="true"] {
        background: #21465a !important;
        color: #7ce8e0 !important;
        border-color: #16b8ad !important;
    }

    button.primary {
        background: #0eaaa2 !important;
        border: 1px solid #0eaaa2 !important;
        color: #ffffff !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
        box-shadow: none !important;
    }

    button.primary:hover {
        background: #0b918b !important;
        border-color: #0b918b !important;
    }

    button.secondary {
        background: #263b53 !important;
        color: #f1f5f9 !important;
        border: 1px solid #49617b !important;
        border-radius: 10px !important;
    }

    .gradio-container button {
        color: #f8fafc !important;
    }

    footer {
        display: none !important;
    }

    /* Unified purple typography across the entire interface */
    html body #root .gradio-container,
    html body #root .gradio-container * {
        color: #c4a7ff !important;
    }

    html body #root .gradio-container input,
    html body #root .gradio-container textarea,
    html body #root .gradio-container select,
    html body #root .gradio-container [role="textbox"],
    html body #root .gradio-container button,
    html body #root .gradio-container th,
    html body #root .gradio-container td,
    html body #root .gradio-container p,
    html body #root .gradio-container span,
    html body #root .gradio-container label,
    html body #root .gradio-container h1,
    html body #root .gradio-container h2,
    html body #root .gradio-container h3,
    html body #root .gradio-container h4 {
        color: #c4a7ff !important;
        -webkit-text-fill-color: #c4a7ff !important;
    }

    html body #root .gradio-container input::placeholder,
    html body #root .gradio-container textarea::placeholder {
        color: #a98be8 !important;
        -webkit-text-fill-color: #a98be8 !important;
        opacity: 1 !important;
    }

    html body #root .gradio-container svg {
        color: #c4a7ff !important;
    }


    @media (max-width: 800px) {
        .gradio-container {
            padding: 12px !important;
        }
        .hero {
            padding: 22px !important;
        }
    }
    """

    with gr.Blocks(
        title="StorageLab | Data Cleaning & RAID Simulator",
        fill_width=True,
        theme=gr.themes.Soft(
            primary_hue="violet",
            secondary_hue="teal",
            neutral_hue="slate"
        ),
        css=css
    ) as app:

        gr.HTML("""
        <div class="hero">
            <h1>StorageLab</h1>
            <p>Data Cleaning & RAID Storage Efficiency Simulator</p>
            <p style="margin-top:10px">
                Clean datasets, inspect storage usage, simulate RAID systems,
                test disk recovery, and export a complete report.
            </p>
        </div>
        """)

        with gr.Row(elem_classes=["section-card"]):
            uploaded_file = gr.File(
                label="Dataset input",
                file_types=[".csv", ".txt"],
                type="filepath"
            )
            gr.Markdown(
                "**Supported formats**  \n"
                "CSV and TXT files  \n\n"
                "**Workflow**  \n"
                "Upload once, then use the project tools in the tabs below."
            )

        with gr.Tabs():

            # DATA CLEANING
            with gr.Tab("🧹 Data Cleaning"):
                gr.Markdown("### Clean and inspect your dataset")
                with gr.Row():
                    with gr.Column(scale=1, elem_classes=["section-card"]):
                        load_button = gr.Button("Load & Clean Dataset", variant="primary")
                        status_output = gr.Textbox(label="Cleaning summary", lines=7)
                    with gr.Column(scale=2, elem_classes=["section-card"]):
                        dataset_output = gr.Dataframe(label="Cleaned dataset preview", interactive=False)

                load_button.click(
                    api["load_and_clean"],
                    inputs=uploaded_file,
                    outputs=[dataset_output, status_output]
                )

                gr.Markdown("### File size comparison")
                with gr.Row():
                    size_button = gr.Button("Compare File Sizes", variant="primary")
                with gr.Row():
                    size_table = gr.Dataframe(label="Cleaning and file-size metrics", interactive=False)
                    size_graph = gr.Plot(label="Before vs. after cleaning")
                size_status = gr.Textbox(label="Explanation", lines=3)
                size_button.click(
                    api["compare_storage_size"],
                    inputs=uploaded_file,
                    outputs=[size_table, size_graph, size_status]
                )

            # RAID SIMULATION
            with gr.Tab("💽 RAID Simulation"):
                gr.Markdown("### RAID workload analysis")
                with gr.Row():
                    total_iops = gr.Slider(0, 10000, value=400, step=50, label="Total IOPS")
                    read_ratio = gr.Slider(0, 1, value=0.75, step=0.01, label="Read ratio")
                    write_ratio = gr.Slider(0, 1, value=0.25, step=0.01, label="Write ratio")
                raid_load_button = gr.Button("Calculate RAID Disk Load", variant="primary")
                with gr.Row():
                    raid_load_table = gr.Dataframe(label="RAID disk load", interactive=False)
                    raid_load_graph = gr.Plot(label="RAID load chart")
                raid_load_button.click(
                    api["raid_load_comparison"],
                    inputs=[total_iops, read_ratio, write_ratio],
                    outputs=[raid_load_table, raid_load_graph]
                )

                gr.Markdown("### Run virtual RAID simulations")
                simulation_button = gr.Button(
                    "Run RAID 0, RAID 5 & RAID 6 Simulation",
                    variant="primary"
                )
                simulation_table = gr.Dataframe(label="Simulation results", interactive=False)
                simulation_status = gr.Textbox(label="Simulation notes", lines=5)
                simulation_button.click(
                    api["run_raid_simulation"],
                    inputs=[uploaded_file, total_iops, read_ratio, write_ratio],
                    outputs=[simulation_table, simulation_status]
                )

                gr.Markdown("### RAID 5 disk failure and recovery")
                with gr.Row():
                    failed_disk = gr.Dropdown(
                        ["Disk 1", "Disk 2", "Disk 3", "Disk 4"],
                        value="Disk 1",
                        label="Select failed disk"
                    )
                    recovery_button = gr.Button("Simulate Failure & Rebuild", variant="primary")
                recovery_status = gr.Textbox(label="Recovery result", lines=7)
                recovery_button.click(
                    api["simulate_raid5_failure_recovery"],
                    inputs=[uploaded_file, failed_disk],
                    outputs=recovery_status
                )

                gr.Markdown("### Recovery history")
                recovery_history_button = gr.Button("Show Recovery History & Chart")
                with gr.Row():
                    recovery_history_table = gr.Dataframe(label="Recovery history", interactive=False)
                    recovery_history_plot = gr.Plot(label="Recovery time vs. file size")
                recovery_history_status = gr.Textbox(label="Recovery statistics", lines=5)
                recovery_history_button.click(
                    api["recovery_history_summary"],
                    inputs=[],
                    outputs=[
                        recovery_history_table,
                        recovery_history_plot,
                        recovery_history_status
                    ]
                )

                gr.Markdown("### Automatic checks")
                self_test_button = gr.Button("Run Recovery and File Tests", variant="secondary")
                self_test_table = gr.Dataframe(label="Test results", interactive=False)
                self_test_button.click(
                    api["run_recovery_self_tests"],
                    inputs=[],
                    outputs=self_test_table
                )

                gr.Markdown("### Simulation history")
                history_button = gr.Button("Show Recorded Runs & Summary")
                history_table = gr.Dataframe(label="Recorded simulations", interactive=False)
                history_summary = gr.Textbox(label="Summary statistics", lines=6)
                history_button.click(
                    api["simulation_summary"],
                    inputs=[],
                    outputs=[history_table, history_summary]
                )

            # CAPACITY AND STORAGE TIME
            with gr.Tab("📊 Capacity & Storage Time"):
                gr.Markdown("### RAID usable capacity")
                with gr.Row():
                    capacity_disks = gr.Number(
                        label="Number of disks (minimum 4)",
                        value=4,
                        precision=0
                    )
                    capacity_disk_size = gr.Number(label="Disk size (GB)", value=200)
                capacity_button = gr.Button("Calculate RAID Capacity", variant="primary")
                with gr.Row():
                    capacity_table = gr.Dataframe(label="Capacity and redundancy", interactive=False)
                    capacity_graph = gr.Plot(label="Usable capacity chart")
                capacity_status = gr.Textbox(label="Capacity notes", lines=4)
                capacity_button.click(
                    api["calculate_usable_capacity"],
                    inputs=[capacity_disks, capacity_disk_size],
                    outputs=[capacity_table, capacity_graph, capacity_status]
                )

                gr.Markdown("### Disk service-time estimation")
                with gr.Row():
                    transfer_rate = gr.Number(label="Transfer rate (MB/s)", value=40)
                    seek_time = gr.Number(label="Average seek time (ms)", value=5)
                    rpm = gr.Number(label="Disk RPM", value=15000)
                time_button = gr.Button("Estimate Storage Time", variant="primary")
                time_table = gr.Dataframe(label="Estimated storage time", interactive=False)
                time_status = gr.Textbox(label="Calculation notes and assumptions", lines=4)
                time_button.click(
                    api["estimate_storage_time"],
                    inputs=[uploaded_file, transfer_rate, seek_time, rpm],
                    outputs=[time_table, time_status]
                )

            # EXPORT
            with gr.Tab("📦 Export Report"):
                gr.Markdown("### Generate a complete project report")
                with gr.Row():
                    output_folder = gr.Textbox(
                        label="Destination folder path",
                        value="reports"
                    )
                    export_disks = gr.Number(
                        label="Number of disks (minimum 4)",
                        value=4,
                        precision=0
                    )
                    export_disk_size = gr.Number(label="Disk size (GB)", value=200)
                with gr.Row():
                    export_transfer = gr.Number(label="Transfer rate (MB/s)", value=40)
                    export_seek = gr.Number(label="Average seek time (ms)", value=5)
                    export_rpm = gr.Number(label="Disk RPM", value=15000)
                export_button = gr.Button("Export Complete Report", variant="primary")
                export_file = gr.File(label="Download ZIP report")
                export_status = gr.Textbox(label="Export status", lines=4)
                export_button.click(
                    api["export_full_report"],
                    inputs=[
                        uploaded_file,
                        output_folder,
                        export_disks,
                        export_disk_size,
                        export_transfer,
                        export_seek,
                        export_rpm
                    ],
                    outputs=[export_file, export_status]
                )

        gr.Markdown(
            "<div style='text-align:center;color:#8d9ab8;padding:18px'>"
            "StorageLab · Data Cleaning & RAID Storage Efficiency Simulator"
            "</div>"
        )

    return app
