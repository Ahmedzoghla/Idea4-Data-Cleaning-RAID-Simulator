# Data Cleaning & RAID Storage Efficiency Simulator

## Run

```bash
python -m pip install -r requirements.txt
python app.py
```

The Gradio interface opens in the browser. Upload a `.csv` or `.txt` file, clean it, compare its original and cleaned size, run the RAID demonstrations, calculate capacity/storage-time estimates, and export a ZIP report.

## Included features

- CSV/TXT loading and metadata/cleaning summary.
- Whitespace trimming, removal of blank text values, missing-value rows, and duplicate rows/lines.
- Before/after file-size comparison and space-saved percentage.
- 64 KB byte-block virtual-disk writes using Python threads.
- RAID 0 round-robin striping and the Lab 5 RAID 5 teaching layout (three data blocks plus XOR parity).
- Simplified RAID 6 storage-layout demonstration and theoretical capacity comparison.
- RAID 5 one-disk failure/rebuild test with verification.
- Capacity, redundancy, disk-load, and Lab 3 service-time estimates.
- CSV, TXT, PNG, and ZIP report export.

## Important scope notes

- The project uses virtual files; timings are not measurements of physical RAID hardware.
- RAID 5 follows the fixed three-data-disk plus one-parity-disk arrangement shown in the supplied Lab 5 example. It is an educational layout, not a full controller implementation with rotating parity.
- RAID 6 is explicitly a simplified demonstration. Genuine dual-parity coding and two-disk recovery are not implemented because the supplied course examples do not provide that algorithm. Do not describe this component as production RAID 6.
- The size ratio compares original and cleaned file sizes; it is not a compression algorithm.
- The storage-time output is a theoretical estimate using the supplied Lab 3 service-time formula and Lab 5 write penalties.

## Course alignment

- Lab 3: average rotational latency, transfer time, and service time.
- Lab 4: file open/read/write operations.
- Lab 5: RAID 0 distribution, XOR parity/recovery, timing, and disk-load concepts.
- Section 7: Pandas CSV/DataFrame cleaning operations.
- Section 8: Gradio interface, DataFrame/Plot outputs, CSV export, and Matplotlib charts.

## Test

```bash
python -m unittest discover -s tests -v
```
