import streamlit as st
import pandas as pd
import re
from collections import Counter

st.set_page_config(page_title="Towers of Babble Solver", layout="wide")
st.title("Towers of Babble — Rack Solver & Stat Explorer")

@st.cache_data
def load_data():
    df = pd.read_csv("babble_data.csv.gz", dtype={"word": str}, keep_default_na=False)
    df["word"] = df["word"].str.lower()

    # Combine MODIFIER_QUALITY and MODIFIER_ACTION into "mod"
    df["kind"] = df["kind"].replace({
        "MODIFIER_QUALITY": "mod",
        "MODIFIER_ACTION": "mod"
    })

    # Convert numeric columns cleanly
    text_cols = {"word", "kind", "affects", "harvestResources", "Meta_Word_Bonuses"}
    for col in df.columns:
        if col not in text_cols:
            try:
                df[col] = pd.to_numeric(df[col])
            except (ValueError, TypeError):
                pass

    # Drop unwanted and redundant Special_/Meta_ columns (keeping Meta_Word_Bonuses)
    cols_to_drop = [
        c for c in df.columns
        if c in {"budget", "targeting", "harvestTypes"}
        or c.startswith("Special_")
        or (c.startswith("Meta_") and c != "Meta_Word_Bonuses")
    ]
    df = df.drop(columns=cols_to_drop, errors="ignore")

    # Rename columns to save horizontal space
    df = df.rename(columns={
        "Word_Length": "length",
        "harvestResources": "resources"
    })

    # Filter out unplayable words shorter than 3 letters
    df = df[df["length"] >= 3].copy()

    return df

@st.cache_data
def extract_filter_options(df):
    tower_opts = set()
    for val in df[df["kind"] == "TOWER"]["affects"]:
        if val:
            for item in val.split(" ; "):
                name = item.split(":")[0].strip()
                if name:
                    tower_opts.add(name)

    harv_opts = set()
    harv_df = df[df["kind"] == "HARVESTER"]
    if "resources" in harv_df.columns:
        for val in harv_df["resources"]:
            if val:
                for res in val.split(","):
                    r = res.strip()
                    if r:
                        harv_opts.add(f"resource: {r}")
    for val in harv_df["affects"]:
        if val:
            for item in val.split(" ; "):
                name = item.split(":")[0].strip()
                if name:
                    harv_opts.add(f"special: {name}")

    mod_opts = set()
    for val in df[df["kind"] == "mod"]["affects"]:
        if val:
            for item in val.split(" ; "):
                clean = re.sub(r"^[+-]?\d+(?:\.\d+)?\s+|^x\d+(?:\.\d+)?\s+", "", item.split(":")[0]).strip()
                if clean:
                    mod_opts.add(clean)

    return sorted(tower_opts), sorted(harv_opts), sorted(mod_opts)

df = load_data()
tower_options, harvester_options, mod_options = extract_filter_options(df)

# Row 1: Rack search, Starts With, Ends With, Word Length
col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
with col1:
    rack = st.text_input("Letters in your rack (use ? for wildcards)", placeholder="e.g. llavgtnale").strip().lower()
with col2:
    starts_with = st.text_input("Starts with", placeholder="e.g. s or st").strip().lower()
with col3:
    ends_with = st.text_input("Ends with", placeholder="e.g. s or ing").strip().lower()
with col4:
    length_input = st.text_input("Word length", placeholder="e.g. 4 or 4-6").strip()

# Row 2: Must Contain / Pattern, Unit Kind, Sort By
r2col1, r2col2, r2col3 = st.columns([2.5, 1, 1.5])
with r2col1:
    must_include = st.text_input(
        'Must contain (jhef = any, "esh" = exact, al*a = gap, al_a = 1-char gap)',
        placeholder='e.g. al*a, al_a, "esh", or jhef'
    ).strip().lower()
with r2col2:
    kind_options = ["ALL"] + sorted([k for k in df["kind"].unique().tolist() if k])
    kind_filter = st.selectbox("Unit Kind", kind_options)
with r2col3:
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    sort_col = st.selectbox("Sort By (Highest First)", ["length"] + [c for c in numeric_cols if c != "length"])

# Row 3: 3 Separate Category Filter Dropdowns
fcol1, fcol2, fcol3 = st.columns(3)
with fcol1:
    tower_filter = st.selectbox("Tower Filter (Specials)", ["Any"] + tower_options)
with fcol2:
    harvester_filter = st.selectbox("Harvester Filter (Resources & Specials)", ["Any"] + harvester_options)
with fcol3:
    mod_filter = st.selectbox("Mod Filter (Stat Bonuses)", ["Any"] + mod_options)

def can_build(word, rack_counts, wildcards):
    if not isinstance(word, str) or not word:
        return False
    needed_wild = 0
    w_counts = Counter(word)
    for ch, cnt in w_counts.items():
        if cnt > rack_counts[ch]:
            needed_wild += cnt - rack_counts[ch]
            if needed_wild > wildcards:
                return False
    return True

def pattern_to_regex(pat):
    regex_parts = []
    for i, ch in enumerate(pat):
        if ch == "^" and i == 0:
            regex_parts.append("^")
        elif ch == "$" and i == len(pat) - 1:
            regex_parts.append("$")
        elif ch in ("_", "?"):
            regex_parts.append("[a-z]")
        elif ch == "*":
            regex_parts.append("[a-z]*")
        elif ch.isalpha():
            regex_parts.append(re.escape(ch))
    return "".join(regex_parts)

def apply_letter_and_pattern_filter(df_in, query):
    tokens = [t.strip() for t in query.split(",") if t.strip()]
    res = df_in
    pattern_chars = {"_", "?", "*", "^", "$"}
    for token in tokens:
        if res.empty:
            return res
        if len(token) >= 2 and token.startswith('"') and token.endswith('"'):
            sub = token[1:-1]
            if sub:
                if any(c in sub for c in pattern_chars):
                    rx = pattern_to_regex(sub)
                    if rx:
                        res = res[res["word"].str.contains(rx, regex=True)]
                else:
                    res = res[res["word"].str.contains(sub, regex=False)]
        elif any(c in token for c in pattern_chars):
            rx = pattern_to_regex(token)
            if rx:
                res = res[res["word"].str.contains(rx, regex=True)]
        else:
            letters = [ch for ch in token if ch.isalpha()]
            if letters:
                req_counts = Counter(letters)
                res = res[res["word"].apply(
                    lambda w: all(Counter(w)[ch] >= cnt for ch, cnt in req_counts.items())
                )]
    return res

def apply_length_filter(df_in, expr):
    expr = expr.replace(" ", "")
    if not expr:
        return df_in
    if expr.isdigit():
        return df_in[df_in["length"] == int(expr)]
    if "-" in expr and not expr.startswith("-"):
        parts = expr.split("-", 1)
        if parts[0].isdigit() and parts[1].isdigit():
            low, high = int(parts[0]), int(parts[1])
            return df_in[(df_in["length"] >= low) & (df_in["length"] <= high)]
    if expr.endswith("+") and expr[:-1].isdigit():
        return df_in[df_in["length"] >= int(expr[:-1])]
    if expr.startswith("-") and expr[1:].isdigit():
        return df_in[df_in["length"] <= int(expr[1:])]
    return df_in

filtered = df.copy()

# Apply Starts With / Ends With / Length filters
if starts_with and not filtered.empty:
    filtered = filtered[filtered["word"].str.startswith(starts_with)]

if ends_with and not filtered.empty:
    filtered = filtered[filtered["word"].str.endswith(ends_with)]

if length_input and not filtered.empty:
    filtered = apply_length_filter(filtered, length_input)

# Apply Unit Kind filter
if kind_filter != "ALL" and not filtered.empty:
    filtered = filtered[filtered["kind"] == kind_filter]

# Apply Tower Filter
if tower_filter != "Any" and not filtered.empty:
    filtered = filtered[
        (filtered["kind"] == "TOWER") &
        (filtered["affects"].str.contains(rf"(?:^| ; ){re.escape(tower_filter)}:", regex=True))
    ]

# Apply Harvester Filter
if harvester_filter != "Any" and not filtered.empty:
    filtered = filtered[filtered["kind"] == "HARVESTER"]
    if harvester_filter.startswith("resource: "):
        res_name = harvester_filter.replace("resource: ", "", 1)
        filtered = filtered[filtered["resources"].str.contains(rf"(?:^|, ){re.escape(res_name)}(?:,|$)", regex=True)]
    elif harvester_filter.startswith("special: "):
        sp_name = harvester_filter.replace("special: ", "", 1)
        filtered = filtered[filtered["affects"].str.contains(rf"(?:^| ; ){re.escape(sp_name)}:", regex=True)]

# Apply Mod Filter
if mod_filter != "Any" and not filtered.empty:
    filtered = filtered[
        (filtered["kind"] == "mod") &
        (filtered["affects"].str.contains(re.escape(mod_filter), regex=True))
    ]

# Apply Must Contain / Pattern filter
if must_include and not filtered.empty:
    filtered = apply_letter_and_pattern_filter(filtered, must_include)

# Apply Rack Letter filter
if rack and not filtered.empty:
    wildcards = rack.count("?") + rack.count("*")
    clean_rack = "".join(ch for ch in rack if ch.isalpha())
    rack_counts = Counter(clean_rack)
    filtered = filtered[filtered["word"].apply(lambda w: can_build(w, rack_counts, wildcards))]

if not filtered.empty and sort_col in filtered.columns:
    filtered = filtered.sort_values(by=sort_col, ascending=False)

st.write(f"**Matching words:** {len(filtered):,}")
st.dataframe(filtered.head(500), width="stretch", height=600, hide_index=True)