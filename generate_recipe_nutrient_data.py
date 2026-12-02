#!/usr/bin/env python3
"""Build recipe-nutrient-data.js from recipe nutrient panels plus estimated backfill.

Panel values remain authoritative. If one of the target nutrients is missing
for a recipe card (choline, omega3, folate, b12), this script backfills it
from card ingredients using the same heuristic profile used in recipes.html.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RECIPES_DIR = ROOT / "recipes"
RECIPES_HTML = ROOT / "recipes.html"
OUTPUT_JS = ROOT / "recipe-nutrient-data.js"

TARGET_KEYS = ("choline", "omega3", "folate", "b12")

DEFAULT_EGG_PROFILE = {
    "cholineMg": 145,
    "omega3Mg": 120,
    "b12Mcg": 0.6,
}


def extract_comment_notes_from_js(text: str) -> dict[str, dict[str, str]]:
    """Extract // comments and attach them to the next field key per recipe entry.

    Comments are returned as a map of:
      recipe_file -> { field_key: note_text }
    and are later stored under each recipe's `_notes` key so they survive JSON rewrites.
    """
    notes: dict[str, dict[str, str]] = {}
    current_recipe: str | None = None
    pending_comments: list[str] = []

    recipe_line = re.compile(r'^\s*"([^"\\]+\.html)"\s*:\s*\{\s*$')
    key_line = re.compile(r'^\s*"([^"\\]+)"\s*:\s*')

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\n")
        stripped = line.strip()

        recipe_match = recipe_line.match(line)
        if recipe_match:
            current_recipe = recipe_match.group(1)
            pending_comments = []
            continue

        if stripped.startswith("//"):
            if current_recipe:
                comment_text = stripped[2:].strip()
                if comment_text:
                    pending_comments.append(comment_text)
            continue

        key_match = key_line.match(line)
        if key_match and current_recipe and pending_comments:
            field_key = key_match.group(1)
            recipe_notes = notes.setdefault(current_recipe, {})
            existing_note = recipe_notes.get(field_key)
            merged_note = " | ".join(pending_comments)
            recipe_notes[field_key] = f"{existing_note} | {merged_note}" if existing_note else merged_note
            pending_comments = []
            continue

        # Any other non-empty line breaks comment->field pairing.
        if stripped:
            pending_comments = []

    return notes


def load_existing_output_map() -> dict[str, dict[str, object]]:
    if not OUTPUT_JS.exists():
        return {}

    text = OUTPUT_JS.read_text()

    # Fast path: parse JSON-style payload directly when possible.
    match = re.search(r"window\.RECIPE_PANEL_NUTRIENTS\s*=\s*(\{[\s\S]*\})\s*;?\s*$", text)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # Fallback: evaluate JS object literal via Node so comment-bearing files can still load.
    node_script = """
const fs = require('fs');
const vm = require('vm');
const sourcePath = process.argv[1];
const src = fs.readFileSync(sourcePath, 'utf8');
const sandbox = { window: {} };
vm.createContext(sandbox);
vm.runInContext(src, sandbox, { timeout: 2000 });
const out = sandbox.window && sandbox.window.RECIPE_PANEL_NUTRIENTS;
if (!out || typeof out !== 'object') {
  process.exit(2);
}
process.stdout.write(JSON.stringify(out));
""".strip()

    try:
        proc = subprocess.run(
            ["node", "-e", node_script, str(OUTPUT_JS)],
            check=True,
            capture_output=True,
            text=True,
        )
        parsed = json.loads(proc.stdout)
        if isinstance(parsed, dict):
            return parsed
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError):
        pass

    return {}


def load_existing_comment_notes() -> dict[str, dict[str, str]]:
    if not OUTPUT_JS.exists():
        return {}
    return extract_comment_notes_from_js(OUTPUT_JS.read_text())


def strip_html(value: str) -> str:
    return re.sub(r"<.*?>", "", value, flags=re.S).strip()


def normalize_ingredient(part: str) -> str:
    value = re.sub(r"\s+", " ", part or "").strip().lower()
    value = re.sub(r"\([^)]*\)", "", value)
    value = value.replace("extra virgin olive oil", "evoo")
    value = value.replace("olive oil", "evoo")
    value = value.replace("omega 3", "omega-3")
    value = value.replace("omega3", "omega-3")
    return re.sub(r"\s+", " ", value).strip()


def estimate_targets_from_ingredients(ingredients_text: str) -> dict[str, float]:
    tokens = [normalize_ingredient(p) for p in (ingredients_text or "").split("\u22c5")]
    unique_tokens = [t for t in dict.fromkeys(tokens) if t]

    totals = {
        "cholineMg": 0.0,
        "omega3Mg": 0.0,
        "folateMcg": 0.0,
        "b12Mcg": 0.0,
        "proteinG": 0.0,
        "fatG": 0.0,
        "satfatG": 0.0,
        "netcarbsG": 0.0,
        "carbsG": 0.0,
        "fiberG": 0.0,
    }

    def has(token: str, terms: list[str]) -> bool:
        return any(term in token for term in terms)

    for token in unique_tokens:
        # Choline (mg)
        if has(token, ["liver"]):
            totals["cholineMg"] += 280
        elif has(token, ["eggs", "egg"]):
            totals["cholineMg"] += DEFAULT_EGG_PROFILE["cholineMg"]
        elif has(token, ["salmon", "sardine", "mackerel", "shrimp", "crab", "oyster"]):
            totals["cholineMg"] += 95
        elif has(token, ["chicken", "turkey", "beef", "pork"]):
            totals["cholineMg"] += 80
        elif has(token, ["yogurt", "kefir", "milk", "mozzarella", "feta", "parmesan"]):
            totals["cholineMg"] += 30
        elif has(token, ["beans", "lentils", "broccoli"]):
            totals["cholineMg"] += 25

        # Omega-3 (mg)
        if has(token, ["salmon"]):
            totals["omega3Mg"] += 1800
        elif has(token, ["sardine", "mackerel"]):
            totals["omega3Mg"] += 1500
        elif has(token, ["oyster", "shrimp", "crab"]):
            totals["omega3Mg"] += 250
        elif has(token, ["eggs", "egg"]):
            totals["omega3Mg"] += DEFAULT_EGG_PROFILE["omega3Mg"]
        elif has(token, ["walnut"]):
            totals["omega3Mg"] += 650
        elif has(token, ["chia"]):
            totals["omega3Mg"] += 900
        elif has(token, ["flax"]):
            totals["omega3Mg"] += 700
        elif has(token, ["hemp"]):
            totals["omega3Mg"] += 350

        # Folate (mcg)
        if has(token, ["spinach", "parsley", "asparagus", "lentils"]):
            totals["folateMcg"] += 80
        elif has(token, ["kale", "beans", "broccoli", "avocado"]):
            totals["folateMcg"] += 50
        elif has(token, ["cabbage", "bell pepper", "tomatoes", "zucchini", "cucumber"]):
            totals["folateMcg"] += 20

        # B12 (mcg)
        if has(token, ["liver"]):
            totals["b12Mcg"] += 8.0
        elif has(token, ["mackerel", "sardine", "salmon"]):
            totals["b12Mcg"] += 2.8
        elif has(token, ["beef", "shrimp", "crab", "oyster"]):
            totals["b12Mcg"] += 2.2
        elif has(token, ["chicken", "turkey", "pork"]):
            totals["b12Mcg"] += 0.7
        elif has(token, ["eggs", "egg"]):
            totals["b12Mcg"] += DEFAULT_EGG_PROFILE["b12Mcg"]
        elif has(token, ["yogurt", "kefir", "milk", "mozzarella", "feta", "parmesan"]):
            totals["b12Mcg"] += 0.4

        # Protein (g)
        if has(token, ["liver"]):
            totals["proteinG"] += 18
        elif has(token, ["salmon", "sardine", "mackerel", "shrimp", "crab", "oyster", "chicken", "turkey", "beef", "pork", "eggs", "egg"]):
            totals["proteinG"] += 12
        elif has(token, ["yogurt", "kefir", "milk", "mozzarella", "feta", "parmesan", "beans", "lentils"]):
            totals["proteinG"] += 6
        elif has(token, ["chia", "hemp", "flax"]):
            totals["proteinG"] += 3

        # Total fat + saturated fat (g)
        if has(token, ["evoo", "olive oil", "almond oil", "avocado oil", "mct oil"]):
            totals["fatG"] += 14
            totals["satfatG"] += 2.0
        elif has(token, ["butter", "heavy cream"]):
            totals["fatG"] += 11
            totals["satfatG"] += 7.0
        elif has(token, ["almond", "walnut", "pecan", "macadamia", "sesame", "hemp", "chia", "flax", "pumpkin seeds"]):
            totals["fatG"] += 8
            totals["satfatG"] += 0.9
        elif has(token, ["avocado", "olives"]):
            totals["fatG"] += 10
            totals["satfatG"] += 1.5
        elif has(token, ["salmon", "sardine", "mackerel", "herring"]):
            totals["fatG"] += 7
            totals["satfatG"] += 1.7
        elif has(token, ["beef", "pork"]):
            totals["fatG"] += 7
            totals["satfatG"] += 3.0
        elif has(token, ["chicken", "turkey"]):
            totals["fatG"] += 4
            totals["satfatG"] += 1.1
        elif has(token, ["eggs", "egg"]):
            totals["fatG"] += 5
            totals["satfatG"] += 1.6
        elif has(token, ["mozzarella", "feta", "parmesan", "cheese", "yogurt", "kefir", "milk", "labneh", "cottage cheese"]):
            totals["fatG"] += 4
            totals["satfatG"] += 2.3

        # Carbohydrates (g)
        if has(token, ["sugar", "honey", "molasses"]):
            totals["netcarbsG"] += 12
            totals["carbsG"] += 12
        elif has(token, ["potato", "sweet potato", "oats", "millet", "rice", "cassava", "flour", "pita", "bread", "cookie", "beans", "lentils", "chickpeas"]):
            totals["netcarbsG"] += 12
            totals["carbsG"] += 14
            totals["fiberG"] += 2
        elif has(token, ["berries", "blueberries", "blackberries", "raspberries", "strawberries", "cantaloupe", "apple", "apricot", "cherries"]):
            totals["netcarbsG"] += 5
            totals["carbsG"] += 6
            totals["fiberG"] += 1
        elif has(token, ["tomatoes", "onion", "carrot", "beet", "pepper"]):
            totals["netcarbsG"] += 3
            totals["carbsG"] += 4
            totals["fiberG"] += 1
        elif has(token, ["broccoli", "cabbage", "kale", "spinach", "zucchini", "cucumber", "mushroom", "asparagus", "artichoke"]):
            totals["netcarbsG"] += 1.5
            totals["carbsG"] += 2.5
            totals["fiberG"] += 1
        elif has(token, ["milk"]):
            totals["netcarbsG"] += 6
            totals["carbsG"] += 6

    totals["cholineMg"] = min(totals["cholineMg"], 420)
    totals["omega3Mg"] = min(totals["omega3Mg"], 2500)
    totals["folateMcg"] = min(totals["folateMcg"], 320)
    totals["b12Mcg"] = min(totals["b12Mcg"], 10)
    totals["proteinG"] = min(totals["proteinG"], 60)
    totals["fatG"] = min(totals["fatG"], 45)
    totals["satfatG"] = min(totals["satfatG"], 18)
    totals["netcarbsG"] = min(totals["netcarbsG"], 35)
    totals["carbsG"] = min(totals["carbsG"], 45)
    totals["fiberG"] = min(totals["fiberG"], 12)

    estimated_calories = (totals["fatG"] * 9.0) + (totals["proteinG"] * 4.0) + (totals["netcarbsG"] * 4.0)

    return {
        "cholineMg": round(totals["cholineMg"]),
        "omega3Mg": round(totals["omega3Mg"]),
        "folateMcg": round(totals["folateMcg"]),
        "b12Mcg": round(totals["b12Mcg"], 1),
        "proteinG": round(totals["proteinG"], 1),
        "fatG": round(totals["fatG"], 1),
        "satfatG": round(totals["satfatG"], 1),
        "netcarbsG": round(totals["netcarbsG"], 1),
        "carbsG": round(totals["carbsG"], 1),
        "fiberG": round(totals["fiberG"], 1),
        "calories": round(estimated_calories),
    }


def parse_unit(amount_text: str) -> str | None:
    low = amount_text.lower().replace("μg", "ug").replace("µg", "ug")
    if re.search(r"\bug\b", low) or "mcg" in low:
        return "mcg"
    if re.search(r"\bmg\b", low):
        return "mg"
    if re.search(r"\bg\b", low):
        return "g"
    return None


def convert_to_canonical(value: float, from_unit: str | None, key: str) -> tuple[float, str]:
    # Canonical planner units: choline/omega3 mg, folate/b12 mcg.
    if key in ("choline", "omega3"):
        if from_unit == "g":
            return value * 1000.0, "mg"
        if from_unit == "mcg":
            return value / 1000.0, "mg"
        return value, "mg"
    if key in ("folate", "b12"):
        if from_unit == "g":
            return value * 1_000_000.0, "mcg"
        if from_unit == "mg":
            return value * 1000.0, "mcg"
        return value, "mcg"
    if key == "calories":
        return value, "kcal"
    if key in ("proteinG", "mufaG", "satfatG", "netcarbsG", "carbsG", "fiberG", "fatG", "viscousFiberG"):
        if from_unit == "mg":
            return value / 1000.0, "g"
        if from_unit == "mcg":
            return value / 1_000_000.0, "g"
        return value, "g"
    return value, from_unit or ""


def key_for_nutrient_name(name_text: str) -> str | None:
    lname = name_text.lower()
    lname = lname.replace("μ", "u").replace("µ", "u")
    if "choline" in lname:
        return "choline"
    if "omega-3" in lname or "omega 3" in lname or "epa" in lname or "dha" in lname:
        return "omega3"
    if "folate" in lname:
        return "folate"
    if "b12" in lname or "vitamin b12" in lname:
        return "b12"
    if "calorie" in lname or "kcal" in lname:
        return "calories"
    if "protein" in lname:
        return "proteinG"
    if "mufa" in lname or "monounsaturated" in lname:
        return "mufaG"
    if "saturated fat" in lname or "saturated fats" in lname:
        return "satfatG"
    if "net carb" in lname:
        return "netcarbsG"
    if "viscous" in lname and "fiber" in lname:
        return "viscousFiberG"
    if "fiber" in lname or "fibre" in lname:
        return "fiberG"
    if "total fat" in lname:
        return "fatG"
    if "carb" in lname:
        return "carbsG"
    return None


class RecipeCardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, str]] = []
        self._in_card = False
        self._card_depth = 0
        self._card: dict[str, str] | None = None
        self._capture_title = False
        self._capture_ingredients = False
        self._title_parts: list[str] = []
        self._ingredients_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: (v or "") for k, v in attrs}
        class_list = set(attr.get("class", "").split())

        if tag == "div" and "recipe-card" in class_list and not self._in_card:
            self._in_card = True
            self._card_depth = 1
            self._card = {"href": "", "file": "", "title": "", "ingredients": ""}
            self._title_parts = []
            self._ingredients_parts = []
            return

        if not self._in_card:
            return

        if tag == "div":
            self._card_depth += 1
            if "recipe-card-title" in class_list:
                self._capture_title = True
        elif tag == "p" and "recipe-card-ingredients" in class_list:
            self._capture_ingredients = True
        elif tag == "a":
            href = attr.get("href", "")
            if href.startswith("recipes/") and href.endswith(".html") and self._card is not None and not self._card["href"]:
                self._card["href"] = href
                self._card["file"] = href.split("/")[-1]

    def handle_endtag(self, tag: str) -> None:
        if not self._in_card:
            return

        if tag == "div" and self._capture_title:
            self._capture_title = False

        if tag == "p" and self._capture_ingredients:
            self._capture_ingredients = False

        if tag == "div":
            self._card_depth -= 1
            if self._card_depth == 0:
                self._finalize_card()

    def handle_data(self, data: str) -> None:
        if not self._in_card:
            return
        if self._capture_title:
            self._title_parts.append(data)
        if self._capture_ingredients:
            self._ingredients_parts.append(data)

    def _finalize_card(self) -> None:
        if not self._card:
            self._in_card = False
            return

        self._card["title"] = " ".join("".join(self._title_parts).split())
        self._card["ingredients"] = " ".join("".join(self._ingredients_parts).split())

        if self._card.get("href"):
            self.cards.append(self._card)

        self._in_card = False
        self._card_depth = 0
        self._card = None
        self._capture_title = False
        self._capture_ingredients = False
        self._title_parts = []
        self._ingredients_parts = []


def parse_panel_target_data(recipe_html: str) -> dict[str, dict[str, object]]:
    pairs = re.findall(
        r"<span\s+class=\"nutr-name\"[^>]*>(.*?)</span>\s*<span\s+class=\"nutr-amount\"[^>]*>(.*?)</span>",
        recipe_html,
        flags=re.S,
    )

    out: dict[str, dict[str, object]] = {}
    for raw_name, raw_amount in pairs:
        name = strip_html(raw_name)
        amount = strip_html(raw_amount)
        key = key_for_nutrient_name(name)
        if not key:
            continue

        nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", amount.replace(",", ""))]
        if not nums:
            continue

        average = sum(nums) / len(nums)
        unit = parse_unit(amount)
        canonical_value, canonical_unit = convert_to_canonical(average, unit, key)
        out[key] = {
            "display": amount,
            "value": canonical_value,
            "unit": canonical_unit,
            "name": name,
            "estimated": False,
        }

    return out


def parse_recipe_cards(recipes_html: str) -> list[dict[str, str]]:
    parser = RecipeCardParser()
    parser.feed(recipes_html)
    parser.close()
    return parser.cards


def get_entry_numeric(entry: dict[str, dict[str, object]], key: str) -> float | None:
    value = entry.get(key, {}).get("value") if isinstance(entry.get(key), dict) else None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not (numeric == numeric):  # NaN guard
        return None
    return numeric


def set_estimated_metric(entry: dict[str, dict[str, object]], key: str, value: float, unit: str, name: str, decimals: int = 1) -> None:
    rounded = round(float(value), decimals)
    if decimals == 0:
        rounded = int(rounded)
    entry[key] = {
        "display": f"~{rounded} {unit} (estimated)",
        "value": float(rounded),
        "unit": unit,
        "name": name,
        "estimated": True,
    }


def is_macro_exception_card(card: dict[str, str]) -> bool:
    title = (card.get("title") or "").lower()
    file_name = (card.get("file") or "").lower()
    return (
        "therapeutic teas" in title
        or "water bottle refill" in title
        or "ceylon cinnamon" in title and "mints" in title
        or file_name in {
            "recipe-therapeutic-teas.html",
            "recipe-water-bottle-refill.html",
            "recipe-ceylon-cinnamon-psyllium-mints.html",
        }
    )


def build_entry_with_backfill(panel_entry: dict[str, dict[str, object]], estimates: dict[str, float], card: dict[str, str]) -> dict[str, dict[str, object]]:
    entry: dict[str, dict[str, object]] = dict(panel_entry)

    estimate_map = {
        "choline": (estimates["cholineMg"], "mg", "Choline (estimated)"),
        "omega3": (estimates["omega3Mg"], "mg", "Omega-3 (estimated)"),
        "folate": (estimates["folateMcg"], "mcg", "Folate (estimated)"),
        "b12": (estimates["b12Mcg"], "mcg", "B12 (estimated)"),
    }

    for key, (value, unit, name) in estimate_map.items():
        if key in entry and entry[key].get("value") is not None:
            continue
        decimals = 1 if key == "b12" else 0
        set_estimated_metric(entry, key, value, unit, name, decimals=decimals)

    if not is_macro_exception_card(card):
        satfat_val = get_entry_numeric(entry, "satfatG")
        netcarbs_val = get_entry_numeric(entry, "netcarbsG")
        carbs_val = get_entry_numeric(entry, "carbsG")
        fiber_val = get_entry_numeric(entry, "fiberG")
        calories_val = get_entry_numeric(entry, "calories")
        protein_val = get_entry_numeric(entry, "proteinG")
        fat_val = get_entry_numeric(entry, "fatG")
        mufa_val = get_entry_numeric(entry, "mufaG")

        if satfat_val is None:
            set_estimated_metric(entry, "satfatG", estimates["satfatG"], "g", "grams — per serving", decimals=1)
            satfat_val = estimates["satfatG"]

        if netcarbs_val is None:
            if carbs_val is not None and fiber_val is not None:
                computed_net = max(carbs_val - fiber_val, 0.0)
                set_estimated_metric(entry, "netcarbsG", computed_net, "g", "grams — per serving", decimals=1)
                netcarbs_val = computed_net
            else:
                set_estimated_metric(entry, "netcarbsG", estimates["netcarbsG"], "g", "grams — per serving", decimals=1)
                netcarbs_val = estimates["netcarbsG"]

        if carbs_val is None:
            if netcarbs_val is not None and fiber_val is not None:
                computed_carbs = max(netcarbs_val + fiber_val, 0.0)
                set_estimated_metric(entry, "carbsG", computed_carbs, "g", "grams — per serving", decimals=1)
                carbs_val = computed_carbs
            else:
                set_estimated_metric(entry, "carbsG", estimates["carbsG"], "g", "grams — per serving", decimals=1)
                carbs_val = estimates["carbsG"]

        if fat_val is None:
            computed_fat = None
            if calories_val is not None and protein_val is not None and netcarbs_val is not None:
                derived = (calories_val - (4.0 * protein_val) - (4.0 * netcarbs_val)) / 9.0
                if derived > 0:
                    computed_fat = derived
            if computed_fat is None and mufa_val is not None and satfat_val is not None:
                derived = mufa_val + satfat_val
                if derived > 0:
                    computed_fat = derived
            if computed_fat is None:
                computed_fat = estimates["fatG"]
            set_estimated_metric(entry, "fatG", computed_fat, "g", "grams — per serving", decimals=1)

    return entry


def main() -> None:
    recipes_html_text = RECIPES_HTML.read_text()
    existing_map = load_existing_output_map()
    existing_comment_notes = load_existing_comment_notes()

    # Migrate legacy // comments into persistent data so future rewrites keep notes.
    for file_name, note_map in existing_comment_notes.items():
        if not note_map:
            continue
        entry = existing_map.setdefault(file_name, {})
        if not isinstance(entry, dict):
            continue
        existing_notes_obj = entry.get("_notes")
        if isinstance(existing_notes_obj, dict):
            notes_obj = existing_notes_obj
        else:
            notes_obj = {}
            entry["_notes"] = notes_obj
        for field_key, note_text in note_map.items():
            if not note_text:
                continue
            if field_key not in notes_obj:
                notes_obj[field_key] = note_text

    # 1) Parse panel data from each recipe page.
    panel_map: dict[str, dict[str, dict[str, object]]] = {}
    for path in sorted(RECIPES_DIR.glob("*.html")):
        panel_map[path.name] = parse_panel_target_data(path.read_text())

    # 2) For each card in recipes.html, ensure all 4 target nutrients exist.
    final_map: dict[str, dict[str, dict[str, object]]] = {}
    cards = parse_recipe_cards(recipes_html_text)
    estimated_backfills = 0

    for card in cards:
        file_name = card["file"]
        base_panel = panel_map.get(file_name, {})
        est = estimate_targets_from_ingredients(card["ingredients"])
        merged = build_entry_with_backfill(base_panel, est, card)
        existing_entry = existing_map.get(file_name)
        if isinstance(existing_entry, dict):
            for key, value in existing_entry.items():
                if key not in merged:
                    merged[key] = value
        estimated_backfills += sum(1 for key in TARGET_KEYS if merged[key].get("estimated"))
        final_map[file_name] = merged

    # 3) Preserve parsed nutrient data for recipe files that are not card-linked.
    for file_name, nutrients in panel_map.items():
        existing_entry = existing_map.get(file_name)
        if isinstance(existing_entry, dict):
            merged = dict(nutrients)
            for key, value in existing_entry.items():
                if key not in merged:
                    merged[key] = value
            final_map.setdefault(file_name, merged)
        else:
            final_map.setdefault(file_name, nutrients)

    js = "window.RECIPE_PANEL_NUTRIENTS = " + json.dumps(final_map, indent=2, ensure_ascii=False) + ";\n"
    OUTPUT_JS.write_text(js)

    card_count = len(cards)
    all4_count = sum(
        1
        for card in cards
        if all(
            final_map.get(card["file"], {}).get(key, {}).get("value") is not None
            for key in TARGET_KEYS
        )
    )

    print(f"Wrote {OUTPUT_JS}")
    print(f"Card-linked recipes: {card_count}")
    print(f"Card-linked recipes with all 4 targets: {all4_count}")
    print(f"Estimated target backfills applied: {estimated_backfills}")
    migrated_note_count = sum(
        1
        for entry in final_map.values()
        if isinstance(entry, dict) and isinstance(entry.get("_notes"), dict) and entry.get("_notes")
    )
    print(f"Recipes with preserved _notes metadata: {migrated_note_count}")


if __name__ == "__main__":
    main()
