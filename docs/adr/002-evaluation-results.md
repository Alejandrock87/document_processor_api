# ADR-002 Evaluation Results

Fecha: 2026-03-12

## Golden Diff Summary

| Case | Fields Present | Fields Correct | Diff Count | Warnings | Elapsed ms | Peak KiB | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| csv_synthetic_golden.json | 24 | 24 | 0 | 0 | 875.16 | 21461.00 | ok |
| docx_synthetic_golden.json | 53 | 53 | 0 | 0 | 96.05 | 2413.33 | ok |
| pdf_fake_golden.json | 11 | 11 | 0 | 0 | 0.78 | 9.47 | ok |
| xls_synthetic_calamine_golden.json | 19 | 19 | 0 | 0 | 1.86 | 9.50 | ok |
| xls_synthetic_xlrd_golden.json | 21 | 21 | 0 | 1 | 4.28 | 46.41 | ok |
| xlsx_synthetic_golden.json | 129 | 129 | 0 | 0 | 30.03 | 233.79 | ok |
| xlsm_synthetic_golden.json | 129 | 129 | 0 | 0 | 26.61 | 433.66 | ok |

## Result

- Cases evaluados: 7
- Diff total: 0
- Criterio: diff_count = 0 por caso
