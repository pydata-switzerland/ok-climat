import argparse
import json
import os
import requests
import glob

URL_TYPE_FILE = "url_type_dict.json"
KEYWORDS_FILE = "keywords_dict.json"
SUBSIDY_DEFS_FILE = "subsidy_defs.json"
TEXTS_DIR = "texts/"

def load_url_type_dict(url_type_dict_path="url_type_dict.json"):
    """Load the url_type_dict.json file."""
    try:
        with open(url_type_dict_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"✗ Error: {url_type_dict_path} not found.")
        return {}
    except Exception as e:
        print(f"✗ Error loading {url_type_dict_path}: {e}")
        return {}
	

def find_files_for_sub_id(sub_id, texts_dir="texts"):
    """Find all files in the texts/ folder that match subID_{sub_id}_*.md."""
    pattern = f"subID_{sub_id}_*.md"
    files = glob.glob(os.path.join(texts_dir, pattern))
    return files

def load_by_subsidy_type(json_file, subsidy_type):
    """Load info for a specific subsidy type from a json dictionary"""
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            json_dict = json.load(f)
        return json_dict.get(subsidy_type, [])
    except Exception as e:
        print(f"✗ Error loading info from json dict: {e}")
        return []    


def analyze(markdown, subsidy_type, subsidy_def, keywords, api_key, model="google/gemini-3.1-flash-lite", temperature=0.1, max_tokens=1500):
	"""This function uses an LLM to analyse a markdown file for subsidy information and returns the results as a dict
	Args:
		markdown : markdown text passed as a string to be analysed by an LLM
		subsidy_type : the name of subsidy that we are looking for
		subsidy_def : the definition of this subsidy 
		keywords : list of str, keywords associated with the subsidy type
		api_key : API key needed to call the LLM via open router 
		model : the LLM model
		temperature : LLM temperature
		max_tokens : maximum of tokens of models output
	Returns:
		python dict with LLM analysis results, i.e. the keys are:
			amount_raw : the total subsidy amount for 10 kW
			raw_response: full raw LLM response to debug
			model: which model produced it
	Raises:
		requests.HTTPError: if the API call to OpenRouter fails
	"""	

	# Default to 0 if no valid subsidy is found
	total_subsidy = "0"  

	# Set prompt
	keywords_str = ", ".join(keywords)
	prompt = (
		f"You are an expert policy assistant reading Swiss municipal documents.\n"
		f"Analyze this document specifically searching for subsidies related to '{subsidy_type}' : {subsidy_def}.\n"
		f"You should look for text with terms/categories in German, French, or Italian similar to: {keywords_str}.\n\n"
		f"If you see a PV subsidy that is calulated as a percentage X of the ProNovo subvention, then to calculate the total subsidy for 10 kW, you have to take X% of 360 CHF per kW and multiple by 10"
		f"Similarily, If a PV subsidy is given per square meter, then assume 1 m2 of solar panels generates 0.5 KW ; so you will need 20 m2 for 10 KW"
		f"Similarily, If a PV-EuaCd subsidy is given per square meter, then assume 1 m2 of solar panels generates 0.2 KW ; so you will need 50 m2 for 10 KW"
		f"Provide a structured extraction containing EXACTLY the following six points:\n"
		f"(1) Is there a subsidy provided: YES/NO\n"
		f"(2) Base amount CHF: [Specify any one-time or fixed amount in CHF, including contributions for monitoring or other requirements, or 0.0 if not found]\n"
		f"(3) Amount CHF per kW: [Specify amount per kW if found or put zero if not found]\n"
		f"(4) Calculate total subsidy amount for 10 kW: [Sum the base amount and the per kW amount times 10. If not possible, note 'N/A'/'Cannot be calculated']\n"
		f"(5) Are there any restrictions for this subsidy: [Describe any special requirements, building constraints, angles, dates, or note 'None']\n"
		f"(6) Raw text blocks (in Markdown): [Extract the exact language passages/paragraphs from the document used to confirm this information, formatted as Markdown (e.g., use bullet points, bold, blockquotes, etc.), if (1) is YES; if not, return 'no subsidy text found']\n\n"
		f"Document Content:\n"
		f"{markdown}"
	)

	# Set web adress for OpenROuter that provides LLM models
	url = "https://openrouter.ai/api/v1/chat/completions"
	
	# HTTP headers, i.e. tells OpenRouter who you are and the format the request is coming in 
	headers = {
		"Authorization": f"Bearer {api_key}",
		"Content-Type": "application/json"
	}

	# Set model, its settings and input message
	data = {
		"model": model, 
		"messages": [
			{
				"role": "user",
				"content": prompt
			}
		],
		"temperature": temperature,
		"max_tokens": max_tokens
	}

	# Send our request to the LLM model
	response = requests.post(url, json=data, headers=headers)
	
	# Raises an error if the API call to OpenROuter fails
	response.raise_for_status()
	
	# Extracts result in a json dict
	result = response.json()

	# Get OpenRouters answers, choices: list of answers, [0] takes the first one, ["message"] is the model's reply and ["content"] is its text 
	analysis_content = result["choices"][0]["message"]["content"]

	# Extract the 10 kW subsidy amount
	for line in analysis_content.split('\n'):
		if line.strip().startswith("4") or "Calculate total subsidy amount for 10 kW" in line:
			parts = line.split(":", 1)
			if len(parts) > 1:
				current_subsidy = parts[1].strip()
				# If a valid subsidy is found, update total_subsidy and break
				if current_subsidy and current_subsidy != "N/A" and current_subsidy != "Cannot be calculated":
					total_subsidy = current_subsidy
					break
			else:
				current_subsidy = line.strip()
				if current_subsidy and current_subsidy != "N/A" and current_subsidy != "Cannot be calculated":
					total_subsidy = current_subsidy
					break

	return {"amount_raw": total_subsidy, "raw_response": analysis_content, "model": model}


def analyze_files_for_sub_id(api_key, files, subsidy_type, keywords_file, subsidy_def):
	"""
	Script runs LLM analysis on documents associated with the subsidy and return the either the first non-zero subsidy amount or zero, if nothing was found.
	Args:
		api_key : API key needed to call the LLM via open router 
		files : list of str, file paths with info on subsidy
		subsidy_type : subsidy type name
		keywords_file : path to JSON file with keywords per subsidy type
		subsidy_def : definition of the subsidy
	Returns:
		Python dict with keys:
			amount_raw : first non-zero amount found, or "0"
			per_file : list of dicts (file, amount_raw, raw_response, error), one per analysed file 
	"""
	
	# Default to 0 if no valid subsidy is found
	total_subsidy = "0"
	
	# Initialise result list
	per_file = []

	# Get keywords for subsidy type
	keywords = load_by_subsidy_type(keywords_file, subsidy_type)
	if not keywords:
		print(f"✗ No keywords found for {subsidy_type}. Skipping...")
		return {"amount_raw": total_subsidy, "per_file": per_file}

	# Run over all files associated with the specific subsidy 
	for file_path in files:
		
		print(f"\n🔍 Analyzing {file_path}...")
		
		try:
			# Open markdown file with subsidy information
			with open(file_path, "r", encoding="utf-8") as f:
				document_content = f.read()
			
			# Call LLM model, analyse and extract its result
			result = analyze(document_content, subsidy_type, subsidy_def, keywords, api_key)
			
			# Append LLM result to list 
			per_file.append({"file": file_path, "amount_raw": result["amount_raw"],
					"raw_response": result["raw_response"], "error": None})

			# Print raw model response
			print(f'\n>>> Printing raw result: \n\n{result["raw_response"]}')
			
			# If subsidy amount is found in one file, save it and quit the loop
			if result["amount_raw"] != "0":
				total_subsidy = result["amount_raw"]
				break

		# Catch errors (e.g. API failure), print them and continue with the next file
		except Exception as e:

			print(f"✗ Error analyzing {file_path}: {e}")

			# Append failed LLM result to list 
			per_file.append({"file": file_path, "amount_raw": None,
					"raw_response": None, "error": str(e)})

			continue

	return {"amount_raw": total_subsidy, "per_file": per_file}
    
def main_LLM_analysis(sub_id, url_type_file=URL_TYPE_FILE, keywords_file=KEYWORDS_FILE, defs_file=SUBSIDY_DEFS_FILE, texts_dir=TEXTS_DIR):

	# Load the url_type_dict to get the subsidy_type
	url_type_dict = load_url_type_dict(url_type_file)
	
	# Raise an error if the dictionary mapping sub_id to subsidy type could not be loaded
	if not url_type_dict:
		raise FileNotFoundError(f"Dictionary holding subsidies not found: {url_type_file}")

	# Raise an error if the sub_id is not in the dictionary
	if sub_id not in url_type_dict:
		raise ValueError(f"Subsidy ID '{sub_id}' not found in {url_type_file}")

	# Get subsidy type
	subsidy_type = url_type_dict[sub_id]["type_subv"]

	# Get subsidy definition
	subsidy_def = load_by_subsidy_type(defs_file, subsidy_type)

	# Raise an error if there is no definition for this subsidy type (setup mistake, not "no subsidy")
	if not subsidy_def:
		raise ValueError(f"No definition for subsidy type '{subsidy_type}' in {defs_file}")

	print(f"\n🔎 Starting analysis for subsidy ID: {sub_id} (Type: {subsidy_type})")

	# Find all text files for this sub_id; raise an error if there are none (the eval labels this "no_input")
	files = find_files_for_sub_id(sub_id, texts_dir)
	if not files:
		raise FileNotFoundError(f"No files found for sub_id {sub_id} in {texts_dir}")
	print(f"Found {len(files)} files for sub_id {sub_id}.")

	# Get the OpenRouter API key from the environment variable; raise an error if it is not set
	api_key = os.getenv("OPENROUTER_API_KEY")
	if not api_key:
		raise EnvironmentError("OPENROUTER_API_KEY environment variable not set. Set it with: export OPENROUTER_API_KEY='your-key-here'")

	# Analyze all files and get the first valid 10 kW subsidy amount
	result = analyze_files_for_sub_id(api_key, files, subsidy_type, keywords_file, subsidy_def)

	# Save the result
	results_dir = "results"
	if not os.path.exists(results_dir):
		os.makedirs(results_dir)

	# Make result dictionary
	result_data = {
		"sub_id": sub_id,
		"subsidy_type": subsidy_type,
		"total_subsidy_10kW": result["amount_raw"],
		"per_file": result["per_file"],
	}
	result_file_path = os.path.join(results_dir, f"{sub_id}_analysis.json")
	with open(result_file_path, "w", encoding="utf-8") as f:
		json.dump(result_data, f, indent=4)

	print(f"\n✅ Analysis completed successfully. Result saved to {result_file_path}")

	return result_data


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description="Analyze Swiss municipal documents for subsidies using LLM.")
	parser.add_argument("--sub_id", required=True, help="Subsidy ID (e.g., 2041).")
	parser.add_argument("--url_type_dict", default=f"{URL_TYPE_FILE}", help="Path to url_type_dict.json file.")
	parser.add_argument("--keywords_file", default=f"{KEYWORDS_FILE}", help="Path to keywords JSON dictionary file.")
	parser.add_argument("--subsidy_def_file", default=f"{SUBSIDY_DEFS_FILE}", help="Path to subsidy defs JSON dictionary file.")
	parser.add_argument("--texts_dir", default=f"{TEXTS_DIR}", help="Path to markdown files to be analysed.")

	args = parser.parse_args()

	main_LLM_analysis(args.sub_id, args.url_type_dict, args.keywords_file, args.subsidy_def_file, args.texts_dir)







# python analyze_subsidies.py --subsidy_file texts/thermische_solaranlagen_luzern.md --subsidy_type PV --keywords_file keywords_dict.json

# python analyze_subsidies.py --subsidy_file texts/thermische_solaranlagen_luzern.md --subsidy_type PV-EauCd --keywords_file keywords_dict.json



#######################

# sub_1 -> gets right
# python analyze_subsidies.py --subsidy_file texts/sub_1_PV-EauCd_site_1779996252.md --subsidy_type PV-EauCd --keywords_file keywords_dict.json

# sub_2 -> does not get right
# python analyze_subsidies.py --subsidy_file texts/sub_2_PV_site_1779996290.md --subsidy_type PV --keywords_file keywords_dict.json

# sub 3 --> gets right
# python analyze_subsidies.py --subsidy_file texts/sub_3_PV_site_1779996437.md --subsidy_type PV --keywords_file keywords_dict.json

# sub 4 --> gets right
# python analyze_subsidies.py --subsidy_file texts/sub_4_PV_site_1779996463.md --subsidy_type PV --keywords_file keywords_dict.json
# sub 4 --> gets right (but the same as above, so we can check consistency)
# python analyze_subsidies.py --subsidy_file texts/sub_4_PV_site_1779996772.md --subsidy_type PV --keywords_file keywords_dict.json
# sub 4 --> gets right (but the same as above, so we can check consistency)
# python analyze_subsidies.py --subsidy_file texts/sub_4_PV_site_1779996796.md --subsidy_type PV --keywords_file keywords_dict.json
# finds zero on these below
# python analyze_subsidies.py --subsidy_file texts/sub_4_PV_site_1779996804.md --subsidy_type PV --keywords_file keywords_dict.json
# python analyze_subsidies.py --subsidy_file texts/sub_4_PV_site_1779996811.md --subsidy_type PV --keywords_file keywords_dict.json



