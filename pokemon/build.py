import asyncio
import json
import logging
import os
import re
import sys

from tcgdexsdk import TCGdex

if "INFO" in sys.argv:
	logging.getLogger().setLevel(logging.INFO)

script_dir = os.path.dirname(os.path.abspath(__file__))

INPUT_SET_CODES = {
	"SMP": "PR-SM",
}

TCGDEX_SET_IDS = {
	"swsh45": "swsh4.5",
	"swsh45sv": "swsh4.5sv",
	"swsh35": "swsh3.5",
}


def parse_card_number(raw_number):
	value = str(raw_number).strip()
	if not value:
		raise ValueError("Card number is empty.")

	match = re.fullmatch(r"([A-Za-z]*)(\d+)([A-Za-z]*)", value)
	if match is None:
		raise ValueError(f"Invalid card number: {raw_number!r}")

	prefix, number, suffix = match.groups()
	if suffix.lower() == "end":
		raise ValueError(f"Invalid card suffix 'end' for number {raw_number!r}.")
	return prefix, number, suffix


def build_code(result, card_set, line_arr, padding=3, suffix=""):
	if suffix and suffix.lower() == "end":
		raise ValueError(f"Invalid card suffix {suffix!r}; 'end' is not a valid Pokémon card ID suffix.")

	raw_number = line_arr[-1].strip()
	number_prefix, number, number_suffix = parse_card_number(raw_number)

	combined_suffix = (number_suffix + suffix).strip()
	if padding > 0 and len(number) < padding:
		number = number.zfill(padding)

	final_code = f"{card_set}-{number_prefix}{number}{combined_suffix}"
	if result.get("prefix"):
		final_code = f"{card_set}-{result['prefix']}{number_prefix}{number}{combined_suffix}"

	return final_code


def generate_card_candidates(result, card_set, line_arr, max_padding=4):
	raw_number = line_arr[-1].strip()
	number_prefix, number, letter_suffix = parse_card_number(raw_number)

	candidate_numbers = []
	for width in range(len(number), max_padding + 1):
		candidate_numbers.append(number.zfill(width))
	candidate_numbers = list(dict.fromkeys(candidate_numbers))
	if not candidate_numbers:
		candidate_numbers = [number]

	for candidate_number in candidate_numbers:
		for extra_suffix in ("", "a", "b"):
			combined_suffix = f"{letter_suffix}{extra_suffix}"
			if combined_suffix.lower() == "end":
				continue
			yield build_code(result, card_set, [*line_arr[:-1], f"{number_prefix}{candidate_number}{combined_suffix}"], padding=0)


async def getCard(tcgdex_client, name):
	return await tcgdex_client.card.get(name)


# Original card type ("type" field), keyed by TCGdex category
CARD_TYPES = {
	"Pokemon": "Pokémon",
	"Trainer": "Trainer",
	"Energy": "Energy",
}

# Pokémon supertype "Category": the evolution stage, keyed by TCGdex stage
POKEMON_STAGES = {
	"Basic": "Basic",
	"Stage1": "Stage 1",
	"Stage2": "Stage 2",
	"VSTAR": "VSTAR",
	"VMAX": "VMAX",
	"V-UNION": "V-UNION",
	"MEGA": "Mega",
	"BREAK": "BREAK",
	"LEVEL-UP": "Lv.X",
	"Restored": "Restored",
}

# Pokémon supertype "Rulebox": stages that are rule-box mechanics themselves
RULEBOX_STAGES = {
	"VSTAR": "VSTAR",
	"VMAX": "VMAX",
	"V-UNION": "V-UNION",
	"BREAK": "BREAK",
	"LEVEL-UP": "Lv.X",
}

# Pokémon supertype "Rulebox": TCGdex name suffixes
RULEBOX_SUFFIXES = {
	"ex": ["ex"],
	"EX": ["EX"],
	"GX": ["GX"],
	"TAG TEAM-GX": ["TAG TEAM", "GX"],
	"V": ["V"],
}

RULE_BOX = "Rule Box"

VALID_TRAINER_SUBTYPES = {
	"Item",
	"Supporter",
	"Tool",
	"Stadium"
}


def pokemon_category(card):
	stage = getattr(card, "stage", None)
	if stage in POKEMON_STAGES:
		return [POKEMON_STAGES[stage]]
	# Some older cards (e.g. Sun & Moon GX) have no stage in TCGdex:
	# without a pre-evolution they can only be Basic.
	if stage is None and not getattr(card, "evolveFrom", None):
		return ["Basic"]
	return []


def pokemon_rulebox(card):
	stage = getattr(card, "stage", None)
	suffix = getattr(card, "suffix", None)
	name = getattr(card, "name", "") or ""

	if stage in RULEBOX_STAGES:
		mechanics = [RULEBOX_STAGES[stage]]
	elif suffix in RULEBOX_SUFFIXES:
		mechanics = list(RULEBOX_SUFFIXES[suffix])
	elif name.startswith("Radiant "):
		mechanics = ["Radiant"]
	else:
		return []

	return [RULE_BOX, *mechanics]


def is_prism_star(card, line):
	name = getattr(card, "name", "") or ""
	return "Prism Star" in line or "◇" in name or "◇" in line


def buildData(card, line):
	logging.info(f"building card: {card}")
	data = {}

	data["game-id"] = "Pokemon"
	data["id"] = card.id
	data["name"] = card.name
	data["cost"] = 0

	if card.image is not None:
		data["small-img"] = card.image + "/low.webp"
		data["large-img"] = card.image + "/high.webp"
	else:
		data["small-img"] = "NONE"
		data["large-img"] = "NONE"

	match card.stage:
		case "Basic":
			data["rank"] = 0
		case "Stage1":
			data["rank"] = 1
		case "Stage2":
			data["rank"] = 2
		case _:
			data["rank"] = "rankless"

	if card.category == "Trainer":
		data["rank"] = "trainer"

	# TCGdex gives some Energy cards the stage "Basic", but Energy never has a numeric rank
	if card.category == "Energy":
		data["rank"] = "rankless"

	types = card.types
	# TCGdex has no type for some basic Energy cards (e.g. hgss1-118): take it from the name
	if not types and card.category == "Energy" and getattr(card, "energyType", None) == "Normal":
		types = [word for word in card.name.split() if word != "Energy"]

	colors = []

	if types:
		for color in types:
			match color:
				case "Fire" | "Fighting":
					colors.append("red")
				case "Water":
					colors.append("blue")
				case "Lightning":
					colors.append("white")
				case "Grass":
					colors.append("green")
				case "Metal" | "Darkness":
					colors.append("black")
				case "Psychic" | "Fairy":
					colors.append("purple")
				case "Dragon":
					colors.append("gold")
				case "Colorless":
					colors.append("colorless")

	if not colors:
		colors.append("colorless")

	data["colors"] = colors

	if card.hp is None:
		data["def"] = ""
	else:
		data["def"] = int(card.hp) / 10

	if card.attacks is None:
		data["dmg"] = 0
	else:
		damage_values = [str(atk.damage) for atk in card.attacks]
		damage_numbers = [
			int(re.sub(r'\D', '', damage))
			for damage in damage_values
			if re.sub(r'\D', '', damage)
		]
		data["dmg"] = max(damage_numbers) / 10 if damage_numbers else 0

	type_tags = []
	card_category = getattr(card, 'category', None)

	if card_category == 'Pokemon':
		type_tags.append('summon')

	if card_category == 'Trainer':
		type_tags.append('backrow')

	if card_category == 'Energy':
		type_tags.append('resource')

	data['types'] = list(dict.fromkeys(type_tags))

	# Original card type: Pokémon / Trainer / Energy
	data["type"] = [CARD_TYPES[card_category]] if card_category in CARD_TYPES else []

	# Supertypes
	supertypes = []
	if card_category == "Pokemon":
		supertypes += pokemon_category(card)
		supertypes += pokemon_rulebox(card)

	# Ace SPEC is mostly Trainers, but a few Energy cards are Ace SPEC too
	rarity = getattr(card, "rarity", None) or ""
	if "ace spec" in rarity.lower():
		supertypes.append("Ace SPEC")

	if card_category == "Energy":
		energy_type = getattr(card, "energyType", None)
		if energy_type == "Special":
			supertypes.append("Special")
		elif energy_type == "Normal":
			supertypes.append("Basic")

	if is_prism_star(card, line):
		supertypes.append("Prism Star")

	data["supertype"] = list(dict.fromkeys(supertypes))

	# Subtypes (read by the website from "grouping"): Trainer kinds only
	subtypes = []
	trainer_type = getattr(card, "trainerType", None)
	if card_category == "Trainer" and trainer_type in VALID_TRAINER_SUBTYPES:
		subtypes.append(trainer_type)

	data["grouping"] = subtypes
	return data


def main():
	with open(os.path.join(script_dir, 'data/pokemonSetInfo.json'), 'r', encoding='utf-8') as file:
		set_data = json.load(file)

	tcgdex = TCGdex()
	output = []
	skipped_cards = []
	output_path = os.path.join(script_dir, '..', 'output.json')

	with open(os.path.join(script_dir, '..', 'input.txt'), 'r', encoding='utf-8') as file:
		for line in file:
			line_arr = line.strip().split()
			if len(line_arr) < 4:
				continue

			logging.info(f'processing line: {line}')

			try:
				set_code = INPUT_SET_CODES.get(line_arr[-2], line_arr[-2])
				result = next(
					(item for item in set_data if item.get("ptcgoCode", None) == set_code),
					None
				)
				if result is None:
					# allow set ids (e.g. "swsh45") in place of set codes
					result = next((item for item in set_data if item.get("id") == set_code), None)

				if result is None:
					raise LookupError(f"no set found for code {line_arr[-2]}")

				if result["id"] == "smp":
					result = {**result, "prefix": "SM"}

				card_set = TCGDEX_SET_IDS.get(result["id"], result["id"])
				card = None
				last_error = None

				for candidate in generate_card_candidates(result, card_set, line_arr):
					try:
						logging.info(f"trying to fetch: {candidate}")
						card = asyncio.run(getCard(tcgdex, candidate))
						if card is not None:
							break
					except Exception as exc:
						last_error = exc
						logging.info(f"card not found for {candidate}: {exc}")

				if card is None:
					reason = f"no card matched any generated ID for set {line_arr[-2]}"
					if last_error is not None:
						reason += f" (last lookup error: {last_error})"
					raise LookupError(reason)

				output.append(buildData(card, line))
			except Exception as exc:
				skipped_cards.append(f"{line.strip()} ({exc})")

	with open(output_path, 'w', encoding='utf-8') as out_file:
		json.dump(output, out_file, indent=2)
	if skipped_cards:
		raise RuntimeError(
			f"Built {len(output)} cards; skipped {len(skipped_cards)} card(s):\n- "
			+ "\n- ".join(skipped_cards)
		)
	logging.info("-- all cards built - no errors --")


if __name__ == "__main__":
	main()