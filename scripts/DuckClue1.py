import duckdb
import pandas as pd

con = duckdb.connect()

file_path = "data2/raw/clue.json"

query = f"""
SELECT 
    id,
    time,
    uid,
    uidType,
    type,
    isLocalIP,
    role,

    params->>'path' AS path,
    params->>'user' AS param_user

FROM read_json_auto('{file_path}')

LIMIT 200;
"""

df = con.execute(query).fetchdf()

pd.set_option('display.max_columns', None)
pd.set_option('display.width', 200)

print(df.to_string(index=False))