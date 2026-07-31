# LANL UEBA Feature Engineering Pipeline -- Summary of Work

Generated : 2026-04-26 20:13:01
Elapsed   : 150.6 minutes
Version   : v3 (Refactored -- High-Performance)

---

## Pipeline Architecture

```
raw/redteam.txt.gz --> Extract 100% critical users --------+
raw/auth.txt.gz    --> Scan unique users -> 10% sample ----+
                                                           |
                                              users_to_keep (global filter)
                                                           |
        +--------------------------------------------------+
        |                                                  |
        v                                                  v
PHASE 1: Baseline                               PHASE 2: Auth Sessions
(known_computers,                               Sessionize per (user,computer)
 known_processes,                               30-min inactivity gap
 known_dns_destinations)                        Cyclical time encoding
        |                                                  |
        v                                                  v
PHASE 3: Proc Features                    PHASE 4: DNS Features
new_process_count                         unique_dns_count
proc_event_density                        new_dns_ratio
        |                                                  |
        +--------------------+-----------------------------+
                             v
                  PHASE 5: Merge + Vectorized Red Team Labeling
                  is_anomaly = 1 if ANY redteam event falls
                  within session window [start_ts, end_ts]
                             |
                             v
             PHASE 6: Output (CSV full + Pickle + sample)
```

---

## Bug Fixes Applied

| Bug | Root Cause | Fix |
|-----|-----------|-----|
| DateParseError: C1 | Column misalignment in proc.txt.gz; pandas tried to parse `computer` column as datetime | Strict `names=PROC_COLUMNS` + `dtype=str` for all columns + `pd.to_numeric` on `timestamp` col ONLY |
| Slow O(n^2) labeling | Row-by-row `iterrows` comparing each session to redteam | Vectorized merge on (src_user, src_computer) + window filter |

---

## Sampling Statistics

| Category                   | Count      |
|---------------------------|------------|
| Red Team (critical) users  | 104 |
| Sampled normal users (10%) | 8,044 |
| Total users_to_keep        | 8,148 |
| Red Team raw events        | 749 |
| Total sessions produced    | 7,614,573 |
| Anomalous sessions (label=1)| 253 |
| Anomaly rate               | 0.003% |

---

## Sessionization Logic

- **Key:** (src_user, src_computer)
- **Timeout:** 1800 seconds (30 minutes inactivity)
- **Algorithm:** Sort events by timestamp per key; start a new session whenever
  the gap between consecutive events exceeds SESSION_GAP.

---

## Feature Definitions

### Authentication Features (Phase 2)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| duration_seconds      | float64  | Session length in seconds |
| total_auth_events     | int32    | Total auth events in session |
| unique_dst_computers  | int32    | Distinct destination computers |
| unique_dst_users      | int32    | Distinct destination users |
| unique_auth_types     | int32    | Distinct authentication methods used |
| success_count         | int32    | Successful auth events |
| failure_rate          | float32  | Fails / total events |
| is_new_computer       | int32    | 1 if any dst_computer not in baseline |
| avg_hour_sin          | float32  | sin(2*pi*avg_hour/24) -- cyclical time encoding |
| avg_hour_cos          | float32  | cos(2*pi*avg_hour/24) -- cyclical time encoding |

### Process Features (Phase 3)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| new_process_count     | int32    | Processes not seen in baseline |
| proc_event_density    | float32  | Process events / session duration (events/sec) |

### DNS Features (Phase 4)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| unique_dns_count      | int32    | Unique DNS destinations queried in session |
| new_dns_ratio         | float32  | New destinations / unique_dns_count |

### Target Label
| Feature     | Type  | Description |
|------------|-------|-------------|
| is_anomaly  | int32 | 1 = session contains a confirmed Red Team event |

---

## Output Files

| File | Description |
|------|-------------|
| `processed/sessions_features.csv` | Full labeled feature dataset (all rows) |
| `processed/sessions_features.pkl` | Pickle format (preserves dtypes for ML) |
| `processed/sessions_features_sample.csv` | First 1,000 rows for quick inspection |
| `processed/baseline_profiles.pkl` | Per-entity behavioral profiles |
| `processed/summary_of_work.md` | This documentation file |

## Design Notes
- Risk Decay factor excluded (handled in inference API layer).
- No StandardScaler applied; scaling is the ML model layer's responsibility.
- Chunked I/O throughout ensures RAM usage stays bounded regardless of file size.
- Immediate per-chunk filtering (users_to_keep) is the primary speed optimization.
