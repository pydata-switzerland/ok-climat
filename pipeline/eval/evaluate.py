import argparse
import re
import pandas as pd
from analyze_subsidies import main_LLM_analysis

#===============================================================
# Run example:

# python -m eval.evaluate --sub_id 118

#===============================================================


# predict, call LLM via analyze()

def predict(df_golden_set, texts_dir):

	predictions = []
	
	for _, row in df_golden_set.iterrows():
		
		sub_id_str = str(row["subv_id"])
		
		try:
			result = main_LLM_analysis(sub_id_str, texts_dir=texts_dir)

			file_error = result["per_file"][0]["error"]
			status = "error" if file_error else "ok"

			predictions.append({"subv_id": row["subv_id"], "status": status,
								"amount_raw": result["total_subsidy_10kW"],
								"raw_response": result["per_file"][0]["raw_response"],
								"error": file_error})
		
		except FileNotFoundError as e:
			predictions.append({"subv_id": row["subv_id"], "status": "no_input",
								"amount_raw": None, "raw_response": None, "error": str(e)})

		except Exception as e:
			predictions.append({"subv_id": row["subv_id"], "status": "error",
								"amount_raw": None, "raw_response": None, "error": str(e)})

	df_pred = pd.DataFrame(predictions)

	return df_pred


# score, do not call LLM via analyze()

def parse_amount(amount_raw):
	"""
	Turn the raw amount text from the LLM into a number (minimal version).

	Takes the first number in the text and removes thousands separators (' and ,).
	Examples: "** 3,250.00 CHF" -> 3250.0, "7'500 fr." -> 7500.0, "0" -> 0.0
	Args:
		amount_raw : str or None, the amount text returned by the LLM step
	Returns:
		float, or None if no number is found
	"""
	if amount_raw is None:
		return None

	# First number in the text: digits, optionally with ' or , separators and decimals
	match = re.search(r"\d[\d',]*(?:\.\d+)?", str(amount_raw))
	if not match:
		return None

	# Remove the thousands separators before converting to a number
	return float(match.group(0).replace("'", "").replace(",", ""))


def score(df_golden_set, df_pred, tolerance=1.0):
	"""
	Compare predictions with the golden set and print a minimal score.

	Each row gets one outcome:
		correct  : parsed amount is within `tolerance` CHF of expected_10kW
		wrong    : parsed amount differs, or no number could be parsed
		no_input : no text file for this subsidy (not counted as an LLM error)
		error    : the LLM call or the pipeline failed
	Args:
		df_golden_set : DataFrame with subv_id and expected_10kW
		df_pred : DataFrame from predict(), with subv_id, status and amount_raw
		tolerance : float, allowed difference in CHF
	Returns:
		DataFrame with one row per subsidy: expected, predicted and outcome
	"""
	# Put expected and predicted values side by side, matched on subv_id
	df = df_golden_set[["subv_id", "expected_10kW"]].merge(df_pred, on="subv_id")

	# Text -> number
	df["predicted_10kW"] = df["amount_raw"].apply(parse_amount)

	def outcome(row):
		# Rows the LLM never saw keep their status from predict()
		if row["status"] in ("no_input", "error"):
			return row["status"]
		if row["predicted_10kW"] is None or pd.isna(row["predicted_10kW"]):
			return "wrong"
		if abs(row["predicted_10kW"] - row["expected_10kW"]) <= tolerance:
			return "correct"
		return "wrong"

	df["outcome"] = df.apply(outcome, axis=1)

	# Accuracy only over rows the LLM actually analysed (correct + wrong)
	n_correct = (df["outcome"] == "correct").sum()
	n_scored = df["outcome"].isin(["correct", "wrong"]).sum()

	print("\nSCORE")
	print(df[["subv_id", "expected_10kW", "predicted_10kW", "outcome"]].to_string(index=False))
	print(f"\nOutcomes: {df['outcome'].value_counts().to_dict()}")
	if n_scored > 0:
		print(f"Accuracy (on analysed rows): {n_correct}/{n_scored} = {n_correct / n_scored:.0%}")

	return df







if __name__ == "__main__":
	parser = argparse.ArgumentParser(description="Evaluate LLM analysis of subsidies against ground truths")
	parser.add_argument("--sub_id", type =int, help="Subsidy ID (e.g., 2041).", default=None)
	parser.add_argument("--golden_set", help="File that hold the golden set, i.e. ground truth", default="eval/golden_set_corrected.csv")
	parser.add_argument("--texts_dir", help="folder with text documents to be read by the LLM", default="texts/")
	args = parser.parse_args()

	sub_id = args.sub_id
	golden_set = args.golden_set
	texts_dir = args.texts_dir

	print(f"\nsubID = {sub_id}")
	print(f"golden_set = {golden_set}\n")

	# Load golden set into pandas dataframe
	df_golden_set = pd.read_csv(golden_set)

	print(f"\nThe golden set contains these subIDs: {df_golden_set["subv_id"].tolist()}\n")

	if sub_id is not None:
		
		print(f"Evaluating a single subID: {sub_id}")

		if sub_id in df_golden_set["subv_id"].tolist():
		
			df_golden_set = df_golden_set[df_golden_set["subv_id"] == sub_id].copy()
		else :
			print(f">>> subID {sub_id} is not in golden set!! Exits\n")
			exit(1)
	else:
		print("Evaluating the full golden set")

	print("\nDATA FRAME\n", df_golden_set[["subv_id"]])

	#====================================
	# Make predictions 

	df_pred = predict(df_golden_set, texts_dir)
	print("\nPREDICTIONS\n", df_pred[["subv_id", "status", "amount_raw", "error"]])

	#====================================
	# Score predictions against the golden set (no LLM calls)

	df_scored = score(df_golden_set, df_pred)


