import time
import streamlit as st
import pandas as pd
import re
from collections import Counter

st.set_page_config(page_title="Towers of Babble Solver", layout="wide")
st.title("Towers of Babble — Rack Solver & Stat Explorer")

VOWELS = set("aeiou")
LETTER_VALUES = {
    "a": 1, "e": 1, "i": 1, "l": 1, "n": 1, "o": 1, "r": 1, "s": 1, "t": 1, "u": 1,
    "d": 2, "g": 2,
    "b": 3, "c": 3, "m": 3, "p": 3,
    "f": 4, "h": 4, "v": 4, "w": 4, "y": 4,
    "k": 5,
    "j": 8, "x": 8,
    "q": 10, "z": 10,
}

LEVEL_MOD_OPTIONS = [
    "Starts with vowel",
    "Ends with vowel",
    "Starts with consonant",
    "Ends with consonant",
    "Bookended",
    "Uses same letter twice",
    "Uses letter worth 2+",
    "Uses letter worth 3+",
]

@st.cache_data
def load_data():
    df = pd.read_csv("babble_data.csv.gz", dtype={"word": str}, keep_default_na=False)
    df["word"] = df["word"].str.lower()

    df["kind"] = df["kind"].replace({
        "MODIFIER_QUALITY": "mod",
        "MODIFIER_ACTION": "mod"
    })

    text_cols = {"word", "kind", "affects", "harvestResources", "resources", "Meta_Word_Bonuses"}
    for col in df.columns:
        if col not in text_cols:
            try:
                df[col] = pd.to_numeric(df[col])
            except (ValueError, TypeError):
                pass

    cols_to_drop = [
        c for c in df.columns
        if c in {"budget", "targeting", "harvestTypes"}
        or c.startswith("Special_")
        or (c.startswith("Meta_") and c != "Meta_Word_Bonuses")
    ]
    df = df.drop(columns=cols_to_drop, errors="ignore")

    df = df.rename(columns={
        "Word_Length": "length",
        "harvestResources": "resources"
    })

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

# Row 1: Rack, Starts With, Ends With, Must Contain / Pattern, Length
r1c1, r1c2, r1c3, r1c4, r1c5 = st.columns([1.8, 1.1, 1.1, 2.2, 0.8])
with r1c1:
    rack = st.text_input("Rack letters", placeholder="e.g. llavgtnale").strip().lower()
with r1c2:
    starts_with = st.text_input("Starts with", placeholder="e.g. a, e, n, l").strip().lower()
with r1c3:
    ends_with = st.text_input("Ends with", placeholder="e.g. s, ed, ing").strip().lower()
with r1c4:
    must_include = st.text_input(
        'Must contain (jhef, "esh", al*a, al_a)',
        placeholder='e.g. al*a, al_a, "esh", or jhef'
    ).strip().lower()
with r1c5:
    length_input = st.text_input("Length", placeholder="4 or 4-6").strip()

# Row 2: Unit Kind, Tower Filter, Harvester Filter, Mod Filter, Sort By
r2c1, r2c2, r2c3, r2c4, r2c5 = st.columns([0.9, 1.3, 1.5, 1.3, 1.2])
with r2c1:
    kind_options = ["ALL"] + sorted([k for k in df["kind"].unique().tolist() if k])
    kind_filter = st.selectbox("Unit Kind", kind_options)
with r2c2:
    tower_filter = st.selectbox("Tower Filter", ["Any"] + tower_options)
with r2c3:
    harvester_filter = st.selectbox("Harvester Filter", ["Any"] + harvester_options)
with r2c4:
    mod_filter = st.selectbox("Mod Filter", ["Any"] + mod_options)
with r2c5:
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    sort_col = st.selectbox("Sort By", ["length"] + [c for c in numeric_cols if c != "length"])

# Row 3: Level Mods, Lock Word into Clear, & Clear Rack Button
r3c1, r3c2, r3c3 = st.columns([3.2, 1.2, 0.8])
with r3c1:
    level_mods = st.multiselect("Level Mods (matches all selected)", LEVEL_MOD_OPTIONS)
with r3c2:
    must_clear_word = st.text_input("Lock word (Clear)", placeholder="e.g. department").strip().lower()
if "clear_mode" not in st.session_state:
    st.session_state.clear_mode = False

def enable_clear_mode():
    st.session_state.clear_mode = True

def disable_clear_mode():
    st.session_state.clear_mode = False

with r3c3:
    st.write("")
    st.write("")
    st.button("Clear Rack", type="primary", use_container_width=True, on_click=enable_clear_mode)








def can_build(word, rack_counts, wildcards=0):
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

def apply_level_mods(df_in, mods):
    res = df_in
    for mod in mods:
        if res.empty:
            return res
        if mod == "Starts with vowel":
            res = res[res["word"].str[0].isin(VOWELS)]
        elif mod == "Ends with vowel":
            res = res[res["word"].str[-1].isin(VOWELS)]
        elif mod == "Starts with consonant":
            res = res[res["word"].apply(lambda w: w[0].isalpha() and w[0] not in VOWELS)]
        elif mod == "Ends with consonant":
            res = res[res["word"].apply(lambda w: w[-1].isalpha() and w[-1] not in VOWELS)]
        elif mod == "Bookended":
            res = res[res["word"].str[0] == res["word"].str[-1]]
        elif mod == "Uses same letter twice":
            res = res[res["word"].apply(lambda w: max(Counter(w).values()) >= 2)]
        elif mod == "Uses letter worth 2+":
            res = res[res["word"].apply(lambda w: any(LETTER_VALUES.get(ch, 0) >= 2 for ch in w))]
        elif mod == "Uses letter worth 3+":
            res = res[res["word"].apply(lambda w: any(LETTER_VALUES.get(ch, 0) >= 3 for ch in w))]
    return res

def build_rack_clear_table(
    df_all,
    rack_str,
    active_level_mods,
    sort_column,
    locked_word="",
    max_words=5,
    max_raw_combos=800,
    max_display=150,
    time_limit=2.0,
):
    if "?" in rack_str or "*" in rack_str:
        return pd.DataFrame(), -1, ""

    clean_letters = [ch for ch in rack_str if ch.isalpha()]
    total_tiles = len(clean_letters)
    if total_tiles < 3:
        return pd.DataFrame(), 0, ""

    rack_counts = Counter(clean_letters)

    # Filter candidate pool by active Level Mods and buildability from rack
    cand_df = df_all[df_all["length"] <= total_tiles].copy()
    if active_level_mods and not cand_df.empty:
        cand_df = apply_level_mods(cand_df, active_level_mods)

    if cand_df.empty:
        return pd.DataFrame(), 0, ""

    cand_df = cand_df[cand_df["word"].apply(lambda w: can_build(w, rack_counts))].copy()
    if cand_df.empty:
        return pd.DataFrame(), 0, ""

    sort_keys = ["length"]
    sort_asc = [False]
    if sort_column in cand_df.columns and sort_column != "length":
        sort_keys.append(sort_column)
        sort_asc.append(False)
    sort_keys.append("word")
    sort_asc.append(True)

    cand_df = cand_df.sort_values(by=sort_keys, ascending=sort_asc).reset_index(drop=True)

    # Validate locked_word if provided
    locked_idx = None
    start_counts = dict(rack_counts)
    start_tiles = total_tiles
    start_combo = []
    start_score = 0.0

    if locked_word:
        matches = cand_df.index[cand_df["word"] == locked_word].tolist()
        if not matches:
            return pd.DataFrame(), -2, f"'{locked_word}' is either not a valid game word, cannot be built from your rack, or violates active Level Mods."
        locked_idx = matches[0]
        w_cnt = Counter(locked_word)
        for ch, cnt in w_cnt.items():
            start_counts[ch] -= cnt
        start_tiles -= len(locked_word)
        start_combo = [locked_idx]
        val = cand_df.loc[locked_idx, sort_column] if sort_column in cand_df.columns else 0.0
        start_score = float(val) if isinstance(val, (int, float)) else 0.0

    cand_list = []
    for idx, row in enumerate(cand_df.itertuples(index=False)):
        w = row.word
        val = getattr(row, sort_column, 0.0) if hasattr(row, sort_column) else 0.0
        val = float(val) if isinstance(val, (int, float)) else 0.0
        cand_list.append((idx, w, len(w), tuple(Counter(w).items()), val))

    exact_combos = []
    start_time = time.perf_counter()

    def backtrack(start_idx, rem_counts, rem_tiles, current_combo, total_score):
        if rem_tiles == 0:
            exact_combos.append((list(current_combo), total_score))
            return

        if (
            len(current_combo) >= max_words
            or rem_tiles < 3
            or len(exact_combos) >= max_raw_combos
            or (time.perf_counter() - start_time) > time_limit
        ):
            return

        if start_idx >= len(cand_list):
            return

        if cand_list[start_idx][2] * (max_words - len(current_combo)) < rem_tiles:
            return

        for i in range(start_idx, len(cand_list)):
            row_idx, w, w_len, w_items, w_val = cand_list[i]
            if w_len > rem_tiles:
                continue
            if w_len * (max_words - len(current_combo)) < rem_tiles:
                break

            possible = True
            for ch, cnt in w_items:
                if cnt > rem_counts.get(ch, 0):
                    possible = False
                    break
            if not possible:
                continue

            next_counts = rem_counts.copy()
            for ch, cnt in w_items:
                next_counts[ch] -= cnt

            current_combo.append(row_idx)
            backtrack(i, next_counts, rem_tiles - w_len, current_combo, total_score + w_val)
            current_combo.pop()

            if len(exact_combos) >= max_raw_combos or (time.perf_counter() - start_time) > time_limit:
                return

    backtrack(0, start_counts, start_tiles, start_combo, start_score)

    if not exact_combos:
        return pd.DataFrame(), 0, ""

    exact_combos.sort(key=lambda x: (len(x[0]), -x[1]))

    # If a specific word is locked in, show ALL combos containing it without anchor deduplication
    if locked_word:
        final_combos = exact_combos[:max_display]
    else:
        claimed_anchors = set()
        final_combos = []
        for row_indices, tot_score in exact_combos:
            combo_words = [cand_list[idx][1] for idx in row_indices]
            if any(w in claimed_anchors for w in combo_words):
                continue
            anchor_idx = min(
                row_indices,
                key=lambda idx: (-cand_list[idx][2], -cand_list[idx][4], cand_list[idx][1])
            )
            claimed_anchors.add(cand_list[anchor_idx][1])
            final_combos.append((row_indices, tot_score))
            if len(final_combos) >= max_display:
                break

    display_cols = ["Combo"] + list(cand_df.columns)
    blank_row = {
        col: (None if col in cand_df.columns and pd.api.types.is_numeric_dtype(cand_df[col]) else "")
        for col in display_cols
    }
    output_rows = []

    for group_num, (row_indices, _) in enumerate(final_combos, start=1):
        if group_num > 1:
            output_rows.append(blank_row.copy())
        for pos, r_idx in enumerate(row_indices):
            row_dict = cand_df.iloc[r_idx].to_dict()
            row_dict["Combo"] = f"Combo #{group_num}" if pos == 0 else ""
            output_rows.append(row_dict)

    result_df = pd.DataFrame(output_rows, columns=display_cols)
    return result_df, len(final_combos), ""







if st.session_state.clear_mode:
    st.button("← Back to Regular Search", on_click=disable_clear_mode)
    if not rack:
        st.warning("Enter the letters in your rack first!")
    elif "?" in rack or "*" in rack:
        st.warning("Rack search skipped because `?` or `*` was entered—use `?` and `*` only in the Must Contain / Pattern box.")
    else:
        if kind_filter != "ALL" or tower_filter != "Any" or harvester_filter != "Any" or mod_filter != "Any":
            st.info("Note: Clear Rack ignores Unit Kind and category dropdown filters so all playable word types can be combined to empty your rack (active Level Mods are still strictly enforced).")

        with st.spinner("Searching for 100% rack-clearing combinations..."):
            combo_df, combo_count, err_msg = build_rack_clear_table(
                df, rack, level_mods, sort_col, locked_word=must_clear_word
            )

        if combo_count == -2:
            st.warning(err_msg)
        elif not combo_df.empty:
            if must_clear_word:
                st.write(f"**100% Rack-clearing combinations using `{must_clear_word}`:** {combo_count} (separated by blank rows)")
            else:
                st.write(f"**Unique 100% Rack-clearing combinations found:** {combo_count} (separated by blank rows)")
            st.dataframe(combo_df, width="stretch", height=650, hide_index=True)
        else:
            if must_clear_word:
                st.warning(f"No 100% rack clear is possible using `{must_clear_word}` with these letters and active Level Mods.")
            else:
                st.warning("No 100% rack clear is possible with these letters and active Level Mods.")
else:
    filtered = df.copy()

    if starts_with and not filtered.empty:
        prefixes = tuple(p.strip() for p in starts_with.split(",") if p.strip())
        if prefixes:
            filtered = filtered[filtered["word"].str.startswith(prefixes)]

    if ends_with and not filtered.empty:
        suffixes = tuple(s.strip() for s in ends_with.split(",") if s.strip())
        if suffixes:
            filtered = filtered[filtered["word"].str.endswith(suffixes)]

    if length_input and not filtered.empty:
        filtered = apply_length_filter(filtered, length_input)

    if kind_filter != "ALL" and not filtered.empty:
        filtered = filtered[filtered["kind"] == kind_filter]

    if tower_filter != "Any" and not filtered.empty:
        filtered = filtered[
            (filtered["kind"] == "TOWER") &
            (filtered["affects"].str.contains(rf"(?:^| ; ){re.escape(tower_filter)}:", regex=True))
        ]

    if harvester_filter != "Any" and not filtered.empty:
        filtered = filtered[filtered["kind"] == "HARVESTER"]
        if harvester_filter.startswith("resource: "):
            res_name = harvester_filter.replace("resource: ", "", 1)
            filtered = filtered[filtered["resources"].str.contains(rf"(?:^|, ){re.escape(res_name)}(?:,|$)", regex=True)]
        elif harvester_filter.startswith("special: "):
            sp_name = harvester_filter.replace("special: ", "", 1)
            filtered = filtered[filtered["affects"].str.contains(rf"(?:^| ; ){re.escape(sp_name)}:", regex=True)]

    if mod_filter != "Any" and not filtered.empty:
        filtered = filtered[
            (filtered["kind"] == "mod") &
            (filtered["affects"].str.contains(re.escape(mod_filter), regex=True))
        ]

    if level_mods and not filtered.empty:
        filtered = apply_level_mods(filtered, level_mods)

    if must_include and not filtered.empty:
        filtered = apply_letter_and_pattern_filter(filtered, must_include)

    # Apply Rack Letter filter (treats ? as wildcard in regular search)
    if rack and not filtered.empty:
        wildcards = rack.count("?")
        clean_rack = "".join(ch for ch in rack if ch.isalpha())
        rack_counts = Counter(clean_rack)
        filtered = filtered[filtered["word"].apply(lambda w: can_build(w, rack_counts, wildcards))]

    if not filtered.empty and sort_col in filtered.columns:
        filtered = filtered.sort_values(by=sort_col, ascending=False)

    st.write(f"**Matching words:** {len(filtered):,}")
    st.dataframe(filtered.head(500), width="stretch", height=600, hide_index=True)
