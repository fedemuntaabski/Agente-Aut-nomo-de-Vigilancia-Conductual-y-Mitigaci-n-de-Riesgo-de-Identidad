"""Aplica (una sola vez, idempotente) los flags de memoria a Fase2/3/5. Comportamiento por defecto = el de siempre.

  Fase2  PFI_PROCESSED_DIR   directorio de salida de los parquets limpios (default ../data/processed)
  Fase3  PFI_LOW_MEM=1       lee solo uid/time/type/location_country, no calcula las columnas de parse_params
                             (ninguna se usa despues), arma las secuencias con groupby y libera intermedios
         PFI_MAX_VALID_FILES limita los parquets 'valid' (solo para medir en partes)
  Fase5  PFI_LOW_MEM=1       np.load(..., mmap_mode='r') de las secuencias
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def cargar(nombre):
    p = REPO / "scripts" / nombre
    raw = p.read_text(encoding="utf-8") if False else open(p, encoding="utf-8", newline="").read()
    return p, raw, json.loads(raw), "\r\n" in raw


def guardar(p, nb, crlf):
    out = json.dumps(nb, indent=1, ensure_ascii=False) + "\n"
    open(p, "w", encoding="utf-8", newline="").write(out.replace("\n", "\r\n") if crlf else out)


def reemplazar(nb, id_, viejo, nuevo):
    c = next((c for c in nb["cells"] if c.get("id") == id_), None) or next(
        c for c in nb["cells"] if viejo in "".join(c["source"]) or nuevo in "".join(c["source"]))  # Fase1 no tiene ids
    src = "".join(c["source"])
    if nuevo in src:
        return
    assert viejo in src, (id_, viejo)
    c["source"] = (src.replace(viejo, nuevo)).splitlines(keepends=True)


# ---- Fase2
p, raw, nb, crlf = cargar("Fase2_limpieza.ipynb")
reemplazar(nb, "6c0321be", "OUTPUT_DIR = Path('../data/processed')\n",
           "import os\nOUTPUT_DIR = Path(os.environ.get('PFI_PROCESSED_DIR', '../data/processed'))  # sandbox: no pisar data/processed\n")
guardar(p, nb, crlf)

# ---- Fase3
p, raw, nb, crlf = cargar("Fase3_engineering.ipynb")
reemplazar(nb, "ff6ae345",
           "df_valid = pd.concat([pd.read_parquet(f) for f in tqdm(valid_files)], ignore_index=True)",
           "import os\nLOW_MEM = os.environ.get('PFI_LOW_MEM') == '1'  # 16 GB: solo las columnas que usan las celdas siguientes\n"
           "if os.environ.get('PFI_MAX_VALID_FILES'):\n    valid_files = valid_files[:int(os.environ['PFI_MAX_VALID_FILES'])]  # solo para medir en partes\n"
           "COLS = ['uid', 'time', 'type', 'location_country'] if LOW_MEM else None\n"
           "df_valid = pd.concat([pd.read_parquet(f, columns=COLS) for f in tqdm(valid_files)], ignore_index=True)")
reemplazar(nb, "47c008bc", "parsed_cols = df_valid.apply(parse_params, axis=1)\ndf_valid = pd.concat([df_valid, parsed_cols], axis=1)",
           "if not LOW_MEM:  # las columnas que arma parse_params no las usa ninguna celda posterior\n    parsed_cols = df_valid.apply(parse_params, axis=1)\n    df_valid = pd.concat([df_valid, parsed_cols], axis=1)")
reemplazar(nb, "66d1049f",
           "for uid in tqdm(df_valid['uid'].unique()):\n    seqs = build_sequences(df_valid, uid)",
           "_por_uid = {u: g[sequence_features].values for u, g in df_valid.groupby('uid', sort=False)} if LOW_MEM else None\n"
           "for uid in tqdm(df_valid['uid'].unique()):\n    seqs = build_sequences(df_valid, uid) if not LOW_MEM else [\n"
           "        _por_uid[uid][i:i+SEQUENCE_LENGTH] for i in range(0, len(_por_uid[uid]) - SEQUENCE_LENGTH + 1, SEQUENCE_LENGTH)]")
guardar(p, nb, crlf)

# ---- Fase5
p, raw, nb, crlf = cargar("Fase5_autoencoders.ipynb")
reemplazar(nb, "59e9a3f8", "X_sequences = np.load(DATA_DIR / 'lstm_sequences.npy')",
           "X_sequences = np.load(DATA_DIR / 'lstm_sequences.npy', mmap_mode='r' if os.environ.get('PFI_LOW_MEM') == '1' else None)")
guardar(p, nb, crlf)


# ---- Flags de sandbox para correr 1->6 de punta a punta sin tocar data/ ni scripts/models/
#   PFI_DATA_PATH / PFI_USER_PROFILE   Fase1 lee/escribe; Fase2 y Fase6 leen el csv de perfiles
#   PFI_PROCESSED_DIR                  tambien lo lee Fase3 (entradas limpias)
#   PFI_SCALER_TRAIN_ONLY=1            Fase3 v1: scalers ajustados solo con train (correccion de la fuga)
p, raw, nb, crlf = cargar("Fase1_analisis.ipynb")
reemplazar(nb, "f824e740", "DATA_PATH = Path('../data/clue_combinado.json')",
           "import os\nDATA_PATH = Path(os.environ.get('PFI_DATA_PATH', '../data/clue_combinado.json'))")
reemplazar(nb, "deca6ed8", "user_profile_df.to_csv('../data/user_profile_entropy.csv', index=False)",
           "user_profile_df.to_csv(os.environ.get('PFI_USER_PROFILE', '../data/user_profile_entropy.csv'), index=False)")
guardar(p, nb, crlf)

p, raw, nb, crlf = cargar("Fase2_limpieza.ipynb")
reemplazar(nb, "4143d6e5", "pd.read_csv('../data/user_profile_entropy.csv')",
           "pd.read_csv(os.environ.get('PFI_USER_PROFILE', '../data/user_profile_entropy.csv'))")
guardar(p, nb, crlf)

p, raw, nb, crlf = cargar("Fase3_engineering.ipynb")
reemplazar(nb, "cd2061cf", "DATA_DIR = sc.REPO_DIR / 'data' / 'processed'  # entradas: siempre las de Fase2 del repo",
           "import os\nDATA_DIR = Path(os.environ['PFI_PROCESSED_DIR']) if os.environ.get('PFI_PROCESSED_DIR') else sc.REPO_DIR / 'data' / 'processed'  # entradas de Fase2")
reemplazar(nb, "b4dde309", "else:\n    X_flat_scaled = scaler.fit_transform(X_flat)",
           "elif os.environ.get('PFI_SCALER_TRAIN_ONLY') == '1':\n"
           "    # v1 corregido: scaler solo sobre train (mismo split por usuario 70/15/15, seed 42, que Fase5)\n"
           "    _u = np.unique(sequence_uid_map)\n    np.random.seed(42)\n    np.random.shuffle(_u)\n"
           "    _tr = set(_u[:int(len(_u) * 0.70)])\n"
           "    scaler.fit(X_sequences[np.isin(np.array(sequence_uid_map), list(_tr))].reshape(-1, n_feat))\n"
           "    X_flat_scaled = scaler.transform(X_flat)\nelse:\n    X_flat_scaled = scaler.fit_transform(X_flat)")
reemplazar(nb, "761762b6", "else:\n    agg_features_scaled[feature_cols] = scaler_iso.fit_transform(agg_features[feature_cols])",
           "elif os.environ.get('PFI_SCALER_TRAIN_ONLY') == '1':\n"
           "    # v1 corregido: scaler solo sobre train (mismo corte p80 que Fase4)\n"
           "    split_date = agg_features.sort_values('date')['date'].quantile(0.8)\n"
           "    scaler_iso.fit(agg_features.loc[agg_features['date'] <= split_date, feature_cols])\n"
           "    agg_features_scaled[feature_cols] = scaler_iso.transform(agg_features[feature_cols])\n"
           "else:\n    agg_features_scaled[feature_cols] = scaler_iso.fit_transform(agg_features[feature_cols])")
guardar(p, nb, crlf)

p, raw, nb, crlf = cargar("Fase6_score_hibrido.ipynb")
reemplazar(nb, "4d6a2406", 'pd.read_csv(sc.REPO_DIR / "data" / "user_profile_entropy.csv")',
           'pd.read_csv(os.environ.get("PFI_USER_PROFILE") or sc.REPO_DIR / "data" / "user_profile_entropy.csv")')
c = next(c for c in nb["cells"] if c["id"] == "1d0722d2")
if "import os" not in "".join(c["source"]):
    c["source"] = ["import os\n"] + c["source"]
guardar(p, nb, crlf)
print("ok")
