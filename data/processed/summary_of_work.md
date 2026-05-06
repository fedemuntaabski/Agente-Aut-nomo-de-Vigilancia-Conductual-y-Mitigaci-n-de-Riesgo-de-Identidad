# LANL UEBA Feature Engineering Pipeline -- Summary of Work

Generated : 2026-05-04 17:05:14
Elapsed   : 135.3 minutes
Version   : v4 (Refactored -- Balanced + Security Engineering)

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
(+/-30s temporal window)                  (+/-30s temporal window)
        |                                                  |
        +--------------------+-----------------------------+
                             v
                  PHASE 5: Merge + Vectorized Red Team Labeling
                             |
                             v
                  PHASE 5.1: Under-sampling (cap normal at 20,000)
                             |
                             v
                  PHASE 5.5: SMOTE Augmentation (max 20%)
                             |
                             v
                  PHASE 5.7: Identity & Security Engineering
                  (Frequency Encoding, SHA-256 PII, HMAC Integrity)
                             |
                             v
                  PHASE 5.9: RobustScaler on numerical features
                             |
                             v
                  PHASE 6: Output (PKL + CSV balanced)
```

---

## Key Fixes in v4

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| Zero-variance proc features | Key mismatch: auth used `src_user` (USER@DOM), proc split on @ to get just USER | Use `user_domain` directly with `normalize_col()` (no split) |
| Zero-variance DNS features | Computer name case/whitespace mismatch + strict temporal window | `normalize_col()` + +/-30s temporal tolerance window |
| Extreme class imbalance | 27 anomalies vs ~1M normal events | Under-sampling to 20,000 normal + SMOTE augmentation |
| DateParseError C1 | Column misalignment in proc.txt.gz | Strict `names=PROC_COLUMNS` + `pd.to_numeric` on timestamp only |

---

## Class Balance Report

| Metric | Value |
|--------|-------|
| Original sessions (pre-balance) | 7,614,573 |
| Normal sessions after cap | 20,000 |
| Original anomalous sessions | 253 |
| Synthetic anomalous samples | 4,050 |
| Total anomalous (original + synthetic) | 4,303 |
| Final dataset size | 24,303 |
| Class balance ratio (normal:anomaly) | 20000:4303 |

---

## Augmentation Parameters

| Parameter | Value |
|-----------|-------|
| Method | SMOTE |
| Parameters | k_neighbors=5, sampling_strategy={1: 4303} |
| Max synthetic cap | 20% of dataset |
| Synthetic samples generated | 4,050 |
| Synthetic as pct of final | 16.7% |

---

## Identity & Security Engineering

| Feature | Method | Details |
|---------|--------|---------|
| src_user_freq | Frequency Encoding | count / total_rows |
| src_computer_freq | Frequency Encoding | count / total_rows |
| src_user (PII) | SHA-256 + deterministic salt | Salt stored in pii_salt.bin |
| row_integrity | HMAC-SHA256 | Key stored in hmac_key.bin |

---

## Scaling

- **Method:** RobustScaler (sklearn)
- **Rationale:** Uses median and IQR, so outliers (anomalies) do not distort the feature space
- **Scaler saved:** `processed/robust_scaler.pkl` for inference reuse

---

## Sampling Statistics

| Category                   | Count      |
|---------------------------|------------|
| Red Team (critical) users  | 104 |
| Sampled normal users (10%) | 8,044 |
| Total users_to_keep        | 8,148 |
| Red Team raw events        | 749 |
| Total sessions produced    | 24,303 |
| Anomalous sessions (label=1)| 4,303 |

---

## Feature Definitions

### Authentication Features (Phase 2)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| duration_seconds      | float32  | Session length in seconds |
| total_auth_events     | float32  | Total auth events in session |
| unique_dst_computers  | float32  | Distinct destination computers |
| unique_dst_users      | float32  | Distinct destination users |
| unique_auth_types     | float32  | Distinct authentication methods used |
| success_count         | float32  | Successful auth events |
| failure_rate          | float32  | Fails / total events |
| is_new_computer       | float32  | 1 if any dst_computer not in baseline |
| avg_hour_sin          | float32  | sin(2*pi*avg_hour/24) -- cyclical time encoding |
| avg_hour_cos          | float32  | cos(2*pi*avg_hour/24) -- cyclical time encoding |

### Process Features (Phase 3)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| new_process_count     | float32  | Processes not seen in baseline |
| proc_event_density    | float32  | Process events / session duration (events/sec) |

### DNS Features (Phase 4)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| unique_dns_count      | float32  | Unique DNS destinations queried in session |
| new_dns_ratio         | float32  | New destinations / unique_dns_count |

### Identity Features (Phase 5.7)
| Feature               | Type     | Description |
|----------------------|----------|-------------|
| src_user_freq         | float32  | Frequency encoding of src_user |
| src_computer_freq     | float32  | Frequency encoding of src_computer |

### Security
| Feature     | Type    | Description |
|------------|---------|-------------|
| row_integrity | string | HMAC-SHA256 checksum for tamper detection |

### Target Label
| Feature     | Type  | Description |
|------------|-------|-------------|
| is_anomaly  | int32 | 1 = session contains a confirmed Red Team event |

---

## Output Files

| File | Description |
|------|-------------|
| `processed/sessions_features_balanced.csv` | Balanced labeled feature dataset |
| `processed/sessions_features_balanced.pkl` | Pickle format (preserves dtypes for ML) |
| `processed/baseline_profiles.pkl` | Per-entity behavioral profiles |
| `processed/robust_scaler.pkl` | Fitted RobustScaler for inference |
| `processed/pii_salt.bin` | Deterministic salt for PII hashing |
| `processed/hmac_key.bin` | Deterministic key for HMAC integrity |
| `processed/summary_of_work.md` | This documentation file |

## Design Notes
- All string keys (src_user, src_computer, user_domain) normalized via `normalize_col()` (strip + upper)
- Proc user_domain used directly WITHOUT split (matches auth src_user format)
- Temporal tolerance of +/-30s applied in Phases 3 & 4 for proc/DNS join
- RobustScaler applied; scaler saved for inference pipeline reuse
- Deterministic salt/key for reproducibility across runs
